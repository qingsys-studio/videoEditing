"""L3 FFmpeg 零 GPU 实操录屏智能精剪与 All-Intra 全关键帧代理流引擎。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
import threading

from engine.contracts.perception_models import SequenceFrameAnalysis
from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR
from engine.renderers.ffmpeg.binaries import resolve_media_binary


@dataclass
class ScreencastEditSlice:
    """单个精剪切片计划（供 FFmpeg filter_complex 消费）。"""

    index: int
    t_start: float
    t_end: float
    motion_kind: str
    speed: float
    crop_norm: Optional[List[float]] = None  # [x, y, w, h] 归一化裁切框，None 表示全画面

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _compute_safe_focus_crop(focus_bbox: Optional[List[float]], max_zoom: float = 1.65) -> Optional[List[float]]:
    """根据 diff_bbox 计算保持 16:9 比例且不越界的局部平滑放大裁切框（零变形、零模糊）。"""
    if not focus_bbox or len(focus_bbox) != 4:
        return None
    bx, by, bw, bh = focus_bbox
    cx = min(0.88, max(0.12, bx + bw * 0.5))
    cy = min(0.88, max(0.12, by + bh * 0.5))
    span = max(bw * 1.6, bh * 1.6, 1.0 / max_zoom)
    crop_w = min(1.0, max(1.0 / max_zoom, span))
    crop_h = crop_w  # 保持与源画幅同比例（16:9 -> 16:9）
    x0 = min(1.0 - crop_w, max(0.0, cx - crop_w * 0.5))
    y0 = min(1.0 - crop_h, max(0.0, cy - crop_h * 0.5))
    return [round(x0, 4), round(y0, 4), round(crop_w, 4), round(crop_h, 4)]


def build_screencast_filter_plan(
    analysis: SequenceFrameAnalysis,
    *,
    max_static_keep_sec: float = 0.5,
    static_fastforward_speed: float = 4.0,
    max_zoom: float = 1.65,
) -> List[ScreencastEditSlice]:
    """将 SequenceFrameAnalysis 转换为智能精剪切片表：裁/快进静止死水段、聚焦局部高光段。"""
    slices: List[ScreencastEditSlice] = []
    idx = 0
    for seg in analysis.segments:
        dur = max(0.0, seg.t_end - seg.t_start)
        if dur < 0.08:
            continue

        if seg.motion_kind == "static":
            if dur >= 1.5:
                # 超过 1.5s 的静止死水段：仅保留开头 0.25s 呼吸锚点，彻底裁掉中间死水
                slices.append(
                    ScreencastEditSlice(
                        index=idx,
                        t_start=round(seg.t_start, 4),
                        t_end=round(seg.t_start + min(max_static_keep_sec, 0.25), 4),
                        motion_kind="static",
                        speed=1.0,
                        crop_norm=None,
                    )
                )
                idx += 1
            else:
                slices.append(
                    ScreencastEditSlice(
                        index=idx,
                        t_start=round(seg.t_start, 4),
                        t_end=round(seg.t_end, 4),
                        motion_kind="static",
                        speed=static_fastforward_speed,
                        crop_norm=None,
                    )
                )
                idx += 1
        elif seg.motion_kind == "local_interaction":
            slices.append(
                ScreencastEditSlice(
                    index=idx,
                    t_start=round(seg.t_start, 4),
                    t_end=round(seg.t_end, 4),
                    motion_kind="local_interaction",
                    speed=1.0,
                    crop_norm=_compute_safe_focus_crop(seg.focus_bbox, max_zoom=max_zoom),
                )
            )
            idx += 1
        elif seg.motion_kind == "scroll":
            slices.append(
                ScreencastEditSlice(
                    index=idx,
                    t_start=round(seg.t_start, 4),
                    t_end=round(seg.t_end, 4),
                    motion_kind="scroll",
                    speed=1.25,
                    crop_norm=None,
                )
            )
            idx += 1
        else:
            slices.append(
                ScreencastEditSlice(
                    index=idx,
                    t_start=round(seg.t_start, 4),
                    t_end=round(seg.t_end, 4),
                    motion_kind=seg.motion_kind,
                    speed=1.0,
                    crop_norm=None,
                )
            )
            idx += 1
    return slices


def build_ffmpeg_filter_complex(
    slices: List[ScreencastEditSlice],
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
) -> str:
    """生成纯 CPU FFmpeg filter_complex 管线（Lanczos 锐利缩放 + bt709 色彩矩阵锁定）。"""
    if not slices:
        return f"[0:v]fps={fps},scale={width}:{height}:flags=lanczos:out_color_matrix=bt709,setsar=1[vout]"

    chains: List[str] = []
    labels: List[str] = []
    for s in slices:
        lbl = f"v{s.index}"
        ops = [
            f"trim=start={s.t_start:.4f}:end={s.t_end:.4f}",
            f"setpts=(PTS-STARTPTS)/{max(0.25, s.speed):.3f}",
        ]
        if s.crop_norm and len(s.crop_norm) == 4:
            cx, cy, cw, ch = s.crop_norm
            ops.append(f"crop=iw*{cw:.4f}:ih*{ch:.4f}:iw*{cx:.4f}:ih*{cy:.4f}")
        ops.append(f"scale={width}:{height}:flags=lanczos:out_color_matrix=bt709")
        ops.append(f"fps={fps}")
        ops.append("setsar=1")
        chains.append(f"[0:v]{','.join(ops)}[{lbl}]")
        labels.append(f"[{lbl}]")

    concat_part = f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[vout]"
    return ";".join(chains + [concat_part])


def render_smart_screencast_clip(
    src_mp4: Path,
    out_mp4: Path,
    analysis: SequenceFrameAnalysis,
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    run_id: str = "screencast",
    timeout_seconds: int = 180,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    """执行零 GPU 智能精剪，输出高保真 bt709 MP4 片段。"""
    ffmpeg_bin = resolve_media_binary("ffmpeg") or "ffmpeg"
    slices = build_screencast_filter_plan(analysis)
    fc = build_ffmpeg_filter_complex(slices, width=width, height=height, fps=fps)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_mp4),
        "-filter_complex",
        fc,
        "-map",
        "[vout]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    DEFAULT_SUPERVISOR.run(cmd, run_id=run_id, timeout=timeout_seconds, cancel_event=cancel_event)
    return {
        "output_mp4": str(out_mp4),
        "slice_count": len(slices),
        "slices": [s.to_dict() for s in slices],
    }


def transcode_all_intra_proxy(
    src_mp4: Path,
    out_proxy_mp4: Path,
    *,
    fps: int = 30,
    run_id: str = "proxy",
    timeout_seconds: int = 180,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """将录屏转为全关键帧（All-Intra, -g 1）代理流，确保 WebView2 离屏随机 seek 零掉帧。"""
    ffmpeg_bin = resolve_media_binary("ffmpeg") or "ffmpeg"
    out_proxy_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_mp4),
        "-an",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "16",
        "-g",
        "1",
        "-keyint_min",
        "1",
        "-bf",
        "0",
        "-pix_fmt",
        "yuv420p",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-movflags",
        "+faststart",
        str(out_proxy_mp4),
    ]
    DEFAULT_SUPERVISOR.run(cmd, run_id=run_id, timeout=timeout_seconds, cancel_event=cancel_event)
    return out_proxy_mp4
