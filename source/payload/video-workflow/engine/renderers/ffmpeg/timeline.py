"""单镜标准化预处理、填充消黑边、微推镜与时间轴硬切/叠化拼接。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence
import shutil

from engine.renderers.ffmpeg.binaries import (
    FFmpegAssemblerError,
    IMAGE_EXTS,
    PreparedShot,
    _escape_drawtext,
    _find_system_fontfile,
    _run_cmd,
    ensure_ffmpeg_tools,
    summarize_ffprobe,
)
from engine.storage.run_store import resolve_effective_work_dir

def _resolve_footage_path(source_asset: str, media_input: Path) -> Path:
    """按绝对路径 -> 相对 media_input -> 文件名递归匹配解析真实素材路径。"""
    direct = Path(source_asset)
    if direct.is_file():
        return direct.resolve()
    rel = media_input / source_asset
    if rel.is_file():
        return rel.resolve()
    target_name = Path(source_asset).name.lower()
    for candidate in media_input.rglob("*"):
        if candidate.is_file() and candidate.name.lower() == target_name:
            return candidate.resolve()
    raise FileNotFoundError(f"未找到 footage 素材 '{source_asset}'（搜索目录: {media_input}）")


def _extract_shot_duration(shot: Dict[str, Any]) -> float:
    for key in ("timeline_duration_sec", "duration_sec"):
        if shot.get(key) is not None:
            val = float(shot[key])
            if val > 0:
                return val
    src_range = shot.get("source_range")
    if isinstance(src_range, dict) and src_range.get("out_sec") is not None:
        in_s = float(src_range.get("in_sec") or 0.0)
        out_s = float(src_range["out_sec"])
        if out_s > in_s:
            return out_s - in_s
    raise FFmpegAssemblerError(f"镜头 {shot.get('shot_id')} 缺少有效的正数时长")


def _render_motion_graphic_placeholder(
    out_path: Path,
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    shot_id: str,
    motion_spec: Dict[str, Any],
) -> None:
    """使用 FFmpeg lavfi 生成带 template_id / headline 标注的确定性非纯黑占位片段。"""
    template_id = str(motion_spec.get("template_id") or "motion_graphic")
    props = motion_spec.get("props") if isinstance(motion_spec.get("props"), dict) else {}
    headline = str(props.get("headline") or props.get("title") or shot_id)

    # 使用深蓝灰底图（#1E293B），避免边缘纯黑触发黑边检测误报
    base_src = f"color=c=#1E293B:s={width}x{height}:r={fps}:d={duration_sec:.3f}"
    font_opt = _find_system_fontfile()
    font_arg = f":fontfile='{font_opt}'" if font_opt else ""

    title_size = max(28, int(min(width, height) * 0.055))
    sub_size = max(20, int(min(width, height) * 0.032))
    vf_drawtext = (
        f"drawbox=x=40:y=40:w={width - 80}:h={height - 80}:color=#38BDF8@0.35:t=4,"
        f"drawtext=text='{_escape_drawtext(headline)}'{font_arg}:fontcolor=white:fontsize={title_size}"
        f":x=(w-text_w)/2:y=(h-text_h)/2-{sub_size},"
        f"drawtext=text='[{_escape_drawtext(template_id)}]'{font_arg}:fontcolor=#94A3B8:fontsize={sub_size}"
        f":x=(w-text_w)/2:y=(h-text_h)/2+{title_size},"
        f"format=yuv420p,setsar=1"
    )
    cmd_with_text = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-f",
        "lavfi",
        "-i",
        base_src,
        "-vf",
        vf_drawtext,
        "-t",
        f"{duration_sec:.3f}",
        "-r",
        f"{fps}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-maxrate",
        "12M",
        "-bufsize",
        "24M",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(out_path),
    ]
    try:
        _run_cmd(cmd_with_text)
    except FFmpegAssemblerError:
        # 若宿主机 ffmpeg 未编译 libfreetype/drawtext，自动回退到纯色彩框底图保证管线不中断
        vf_fallback = (
            f"drawbox=x=40:y=40:w={width - 80}:h={height - 80}:color=#38BDF8@0.5:t=6,"
            f"format=yuv420p,setsar=1"
        )
        _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-f",
                "lavfi",
                "-i",
                base_src,
                "-vf",
                vf_fallback,
                "-t",
                f"{duration_sec:.3f}",
                "-r",
                f"{fps}",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(out_path),
            ]
        )


def _normalize_footage_clip(
    src_path: Path,
    out_path: Path,
    width: int,
    height: int,
    fps: float,
    in_sec: float,
    duration_sec: float,
    push_in: bool = False,
) -> None:
    """将单条实拍视频/图片标准化为指定分辨率、帧率、yuv420p 且无黑边的无音轨片段。"""
    is_image = src_path.suffix.lower() in IMAGE_EXTS
    total_frames = max(1, int(round(duration_sec * fps)))

    if push_in:
        # 平滑微推镜（1.0x -> 1.08x 缓慢推进，始终满画幅无黑边）
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"zoompan=z='1+0.08*on/{total_frames}':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={width}x{height}:fps={fps},"
            f"format=yuv420p,setsar=1"
        )
    else:
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"fps={fps},format=yuv420p,setsar=1"
        )

    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner"]
    if is_image:
        cmd += ["-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(src_path)]
    else:
        if in_sec > 0:
            cmd += ["-ss", f"{in_sec:.3f}"]
        cmd += ["-i", str(src_path), "-t", f"{duration_sec:.3f}"]

    cmd += [
        "-vf",
        vf,
        "-r",
        f"{fps}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-maxrate",
        "12M",
        "-bufsize",
        "24M",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(out_path),
    ]
    _run_cmd(cmd)


def prepare_normalized_shots(
    workspace_root: Path,
    brief: Dict[str, Any],
    blueprint: Dict[str, Any],
    work_dir: Path,
    dry_run: bool = False,
) -> List[PreparedShot]:
    """对 edit-blueprint.yaml 中的全部镜头执行标准化预处理。"""
    ensure_ffmpeg_tools()
    work_dir.mkdir(parents=True, exist_ok=True)
    production_dir = resolve_effective_work_dir(workspace_root)
    media_input = Path(str((brief.get("media") or {}).get("input") or "")).resolve()

    fmt = brief.get("format") or {}
    width = int(fmt.get("width") or 1080)
    height = int(fmt.get("height") or 1920)
    fps = float(fmt.get("fps") or 30)

    shots = ((blueprint.get("assembly_plan") or {}).get("shots") or [])
    if not shots:
        raise FFmpegAssemblerError("assembly_plan.shots 为空，无法执行 FFmpeg 装配")

    prepared: List[PreparedShot] = []
    for idx, shot in enumerate(shots):
        shot_id = str(shot.get("shot_id") or f"S{idx + 1:02d}")
        beat_id = str(shot.get("beat_id") or "")
        shot_kind = str(shot.get("shot_kind") or "footage").strip()
        duration_sec = _extract_shot_duration(shot)
        safe_id = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in shot_id)
        out_clip = work_dir / f"shot_{idx:03d}_{safe_id}.mp4"

        motion_placeholder = False
        if shot_kind == "motion_graphic":
            rendered_dir = production_dir / "rendered-graphics"
            pre_rendered: Optional[Path] = None
            for ext in (".mp4", ".mov"):
                cand = rendered_dir / f"{shot_id}{ext}"
                if cand.is_file():
                    pre_rendered = cand
                    break

            if pre_rendered is not None and not dry_run:
                _normalize_footage_clip(
                    src_path=pre_rendered,
                    out_path=out_clip,
                    width=width,
                    height=height,
                    fps=fps,
                    in_sec=0.0,
                    duration_sec=duration_sec,
                    push_in=False,
                )
            else:
                motion_spec = shot.get("motion_spec") or shot.get("motion_graphic_spec") or {}
                _render_motion_graphic_placeholder(
                    out_path=out_clip,
                    width=width,
                    height=height,
                    fps=fps,
                    duration_sec=duration_sec,
                    shot_id=shot_id,
                    motion_spec=motion_spec if isinstance(motion_spec, dict) else {},
                )
                motion_placeholder = True
        else:
            src_asset = str(shot.get("source_asset") or "").strip()
            if not src_asset:
                raise FFmpegAssemblerError(f"footage 镜头 {shot_id} 缺少 source_asset")
            src_path = _resolve_footage_path(src_asset, media_input)
            src_range = shot.get("source_range") if isinstance(shot.get("source_range"), dict) else {}
            in_sec = float(src_range.get("in_sec") or 0.0)
            motion_flag = str(shot.get("motion") or shot.get("camera_motion") or "").lower()
            push_in = bool(shot.get("push_in")) or motion_flag == "push_in"
            _normalize_footage_clip(
                src_path=src_path,
                out_path=out_clip,
                width=width,
                height=height,
                fps=fps,
                in_sec=in_sec,
                duration_sec=duration_sec,
                push_in=push_in,
            )

        raw_trans = str(shot.get("transition_in") or shot.get("transition") or "").strip().lower()
        # 动感转场映射表：将导演转场语义映射至 FFmpeg 高质感 xfade 滤镜，避免非显式 hard_cut 被静默降级为生硬硬切
        _XFADE_CYCLE = ("smoothleft", "dissolve", "wipeleft", "circleopen", "smoothright", "slideleft")
        _XFADE_MAP = {
            "cross_dissolve": "dissolve",
            "dissolve": "dissolve",
            "fade": "fade",
            "whip_pan": "smoothleft",
            "whip_pan_left": "smoothleft",
            "whip_pan_right": "smoothright",
            "match_cut": "circleopen",
            "zoom_in": "zoomin",
            "wipe": "wipeleft",
            "laser_prism_wipe": "wiperight",
            "glitch_slice": "pixelize",
            "voxel_shatter": "pixelize",
            "blinds_3d_flip": "horzopen",
            "ink_brush_sweep": "smoothright",
            "comic_speed_slam": "slideleft",
        }
        trans_dur = 0.0
        if idx > 0 and raw_trans != "hard_cut":
            xfade_name = _XFADE_MAP.get(raw_trans) or _XFADE_CYCLE[(idx - 1) % len(_XFADE_CYCLE)]
            raw_td = float(shot.get("transition_duration_sec") or 0.28)
            prev_dur = prepared[idx - 1].duration_sec
            trans_dur = min(raw_td, max(0.08, min(prev_dur, duration_sec) * 0.35))
            trans_in = f"xfade:{xfade_name}"
        else:
            trans_in = "hard_cut"

        prepared.append(
            PreparedShot(
                index=idx,
                shot_id=shot_id,
                beat_id=beat_id,
                shot_kind=shot_kind,
                clip_path=out_clip,
                duration_sec=duration_sec,
                transition_in=trans_in,
                transition_duration_sec=trans_dur,
                motion_placeholder_used=motion_placeholder,
            )
        )

    return prepared


def concat_video_timeline(
    prepared_shots: Sequence[PreparedShot],
    out_video_path: Path,
    fps: float,
) -> float:
    """将标准化后的单镜片段按硬切或 xfade 短叠化拼接为完整无音轨视频时间轴，返回精确预期时长。"""
    if not prepared_shots:
        raise FFmpegAssemblerError("没有可拼接的镜头片段")

    if len(prepared_shots) == 1:
        shutil.copy2(prepared_shots[0].clip_path, out_video_path)
        return prepared_shots[0].duration_sec

    has_xfade = any(
        (s.transition_in == "cross_dissolve" or s.transition_in.startswith("xfade:")) and s.transition_duration_sec > 0
        for s in prepared_shots[1:]
    )
    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner"]
    for s in prepared_shots:
        cmd += ["-i", str(s.clip_path)]

    if not has_xfade:
        inputs_tag = "".join(f"[{i}:v]" for i in range(len(prepared_shots)))
        filter_complex = f"{inputs_tag}concat=n={len(prepared_shots)}:v=1:a=0[vout]"
        expected_dur = sum(s.duration_sec for s in prepared_shots)
    else:
        filter_parts: List[str] = []
        for i in range(len(prepared_shots)):
            filter_parts.append(f"[{i}:v]fps={fps},format=yuv420p,settb=AVTB[v{i}]")
        cur_label = "v0"
        cur_dur = prepared_shots[0].duration_sec
        for i in range(1, len(prepared_shots)):
            nxt = prepared_shots[i]
            out_label = "vout" if i == len(prepared_shots) - 1 else f"vx{i}"
            if (nxt.transition_in == "cross_dissolve" or nxt.transition_in.startswith("xfade:")) and nxt.transition_duration_sec > 0:
                td = nxt.transition_duration_sec
                xf_mode = nxt.transition_in.split(":", 1)[1] if nxt.transition_in.startswith("xfade:") else "fade"
                # 补足叠化重叠缓冲时长（tpad），确保 xfade 后总时长严格等于各镜头目标时长之和，消除音画字幕漂移
                pad_label = f"vpad{i}"
                offset = max(0.0, cur_dur)
                filter_parts.append(
                    f"[{cur_label}]tpad=stop_mode=clone:stop_duration={td:.3f},settb=AVTB[{pad_label}]"
                )
                filter_parts.append(
                    f"[{pad_label}][v{i}]xfade=transition={xf_mode}:duration={td:.3f}:offset={offset:.3f},settb=AVTB[{out_label}]"
                )
                cur_dur = round(cur_dur + nxt.duration_sec, 3)
            else:
                filter_parts.append(f"[{cur_label}][v{i}]concat=n=2:v=1:a=0,settb=AVTB[{out_label}]")
                cur_dur = round(cur_dur + nxt.duration_sec, 3)
            cur_label = out_label
        filter_complex = ";".join(filter_parts)
        expected_dur = cur_dur

    cmd += [
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-r",
        f"{fps}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-maxrate",
        "12M",
        "-bufsize",
        "24M",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(out_video_path),
    ]
    _run_cmd(cmd)
    return round(expected_dur, 3)


