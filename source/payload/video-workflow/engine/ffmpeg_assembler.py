"""纯 FFmpeg 独立时间轴装配与渲染后端（无 DaVinci Resolve 依赖）。

仅依赖 Python 3.12 标准库、PyYAML 与宿主机 ffmpeg/ffprobe：
- 单镜标准化预处理（支持 footage 填充裁切消黑边、push_in 平滑微推镜、motion_graphic 资产加载或确定性 lavfi 占位）
- 时间轴拼接与短叠化转场（硬切 concat / xfade cross_dissolve）
- 多轨音频混合（48kHz 立体声：旁白 + 预衰减 BGM + 可选 sfx-cues.json，无音轨时自动补静音轨）
- 字幕烧录（复用 canonical-to-external-ass.py + FFmpeg ass 滤镜）与 final-render-contract.json 契约对齐
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import json
import shutil
import subprocess
import sys

import yaml

from engine.state_machine import resolve_production_dir


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


class FFmpegAssemblerError(RuntimeError):
    """FFmpeg 装配或渲染失败异常。"""


@dataclass
class PreparedShot:
    """标准化预处理后的单镜产物信息。"""

    index: int
    shot_id: str
    beat_id: str
    shot_kind: str
    clip_path: Path
    duration_sec: float
    transition_in: str = "hard_cut"
    transition_duration_sec: float = 0.0
    motion_placeholder_used: bool = False


@dataclass
class RenderOutputResult:
    """最终成片渲染与契约产出摘要。"""

    final_mp4_path: Path
    clean_master_path: Path
    contract_path: Path
    ass_path: Optional[Path]
    has_subtitles: bool
    has_real_audio: bool
    expected_duration_sec: float
    width: int
    height: int
    fps: float
    ffprobe_summary: Dict[str, Any]


def ensure_ffmpeg_tools() -> None:
    """检查宿主机 ffmpeg 与 ffprobe 是否可执行。"""
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise FFmpegAssemblerError(f"REQUIRED_TOOL_MISSING: 未在 PATH 中找到 {tool}")


def _run_cmd(cmd: Sequence[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        list(cmd),
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise FFmpegAssemblerError(
            f"命令执行失败 (exit={proc.returncode}): {' '.join(cmd)}\n"
            f"STDERR:\n{proc.stderr[-1200:]}"
        )
    return proc


def probe_media(path: Path) -> Dict[str, Any]:
    """调用 ffprobe 获取媒体流与容器元数据。"""
    proc = _run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    return json.loads(proc.stdout)


def summarize_ffprobe(path: Path) -> Dict[str, Any]:
    """提取精简 ffprobe 指标摘要。"""
    raw = probe_media(path)
    streams = raw.get("streams") or []
    fmt = raw.get("format") or {}
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fps_val = 0.0
    if v and v.get("r_frame_rate"):
        rate = str(v["r_frame_rate"])
        if "/" in rate:
            num, den = rate.split("/", 1)
            fps_val = round(float(num) / float(den), 3) if float(den) else 0.0
        else:
            fps_val = float(rate)
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size if path.is_file() else 0,
        "duration_sec": round(float(fmt.get("duration") or 0.0), 3),
        "video_codec": v.get("codec_name") if v else None,
        "width": int(v.get("width") or 0) if v else 0,
        "height": int(v.get("height") or 0) if v else 0,
        "fps": fps_val,
        "pix_fmt": v.get("pix_fmt") if v else None,
        "audio_codec": a.get("codec_name") if a else None,
        "audio_sample_rate": int(a.get("sample_rate") or 0) if a else 0,
        "audio_channels": int(a.get("channels") or 0) if a else 0,
    }


def escape_ffmpeg_filter_path(path: Path) -> str:
    """将路径转义为 FFmpeg ass/subtitles 滤镜可安全解析的格式（兼容 Windows 盘符）。"""
    posix = str(path.resolve()).replace("\\", "/")
    posix = posix.replace(":", r"\:")
    posix = posix.replace("'", r"\'")
    return posix


def _escape_drawtext(text: str) -> str:
    s = str(text or "")
    s = s.replace("\\", "\\\\")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    s = s.replace("%", "\\%")
    return s


def _find_system_fontfile() -> Optional[str]:
    """在 Windows/Linux 上定位可用的系统字体供 drawtext 使用。"""
    candidates = (
        Path("C:/Windows/Fonts/msyhbd.ttc"),
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    for fp in candidates:
        if fp.is_file():
            return escape_ffmpeg_filter_path(fp)
    return None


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
    production_dir = resolve_production_dir(workspace_root)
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

        trans_in = str(shot.get("transition_in") or shot.get("transition") or "hard_cut").strip().lower()
        trans_dur = 0.0
        if idx > 0 and trans_in in ("cross_dissolve", "dissolve", "fade"):
            raw_td = float(shot.get("transition_duration_sec") or 0.25)
            prev_dur = prepared[idx - 1].duration_sec
            trans_dur = min(raw_td, max(0.05, min(prev_dur, duration_sec) * 0.4))
            trans_in = "cross_dissolve"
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

    has_xfade = any(s.transition_in == "cross_dissolve" and s.transition_duration_sec > 0 for s in prepared_shots[1:])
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
            if nxt.transition_in == "cross_dissolve" and nxt.transition_duration_sec > 0:
                td = nxt.transition_duration_sec
                offset = max(0.0, cur_dur - td)
                filter_parts.append(
                    f"[{cur_label}][v{i}]xfade=transition=fade:duration={td:.3f}:offset={offset:.3f},settb=AVTB[{out_label}]"
                )
                cur_dur = offset + nxt.duration_sec
            else:
                filter_parts.append(f"[{cur_label}][v{i}]concat=n=2:v=1:a=0,settb=AVTB[{out_label}]")
                cur_dur += nxt.duration_sec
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


def _discover_audio_sources(
    workspace_root: Path,
    brief: Dict[str, Any],
) -> Tuple[Optional[Path], Optional[Tuple[Path, float]], List[Tuple[Path, float, float]]]:
    """发现旁白音轨、BGM 音轨(path, volume)与可选 sfx-cues.json 事件列表(path, start_sec, volume)。"""
    production_dir = resolve_production_dir(workspace_root)
    assets = brief.get("assets") or {}
    features = brief.get("features") or {}

    # 1. 旁白音轨
    voice_path: Optional[Path] = None
    brief_voice = str(((assets.get("voice") or {}).get("path")) or "").strip()
    if brief_voice and Path(brief_voice).is_file():
        voice_path = Path(brief_voice).resolve()
    else:
        audit_file = production_dir / "media-audit.json"
        if audit_file.is_file():
            audit = json.loads(audit_file.read_text(encoding="utf-8"))
            audio_items = (audit.get("assets") or {}).get("audio") or []
            for item in audio_items:
                fname = str(item.get("filename") or "").lower()
                if any(k in fname for k in ("bgm", "music")):
                    continue
                cand = Path(str(item.get("absolute_path") or ""))
                if cand.is_file():
                    voice_path = cand.resolve()
                    break

    # 2. BGM 音轨（优先派生后的 music-bed.wav；若无外部 BGM 且为 product-launch-kinetic，自动铺底 default_ambient_bed.wav）
    bgm_info: Optional[Tuple[Path, float]] = None
    engine_sfx_dir = Path(__file__).resolve().parent.parent / "runtime" / "sfx"
    ws_sfx_dir = workspace_root / "video-workflow" / "runtime" / "sfx"
    if features.get("background_music", True):
        for bed_name in ("music-bed.wav", "music-bed.mp3", "music-bed.m4a"):
            bed_path = production_dir / bed_name
            if bed_path.is_file():
                bgm_info = (bed_path.resolve(), 1.0)
                break
        if bgm_info is None:
            # 优先尝试通过共享曲库 asset_id 解析
            asset_id = str(((assets.get("music") or {}).get("asset_id")) or "").strip()
            resolve_tool = Path(__file__).resolve().parent.parent / "tools" / "shared-asset-resolve.py"
            if asset_id and resolve_tool.is_file():
                try:
                    proc = subprocess.run(
                        [sys.executable, str(resolve_tool), "--asset-id", asset_id],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        check=False,
                    )
                    if proc.returncode == 0 and proc.stdout.strip():
                        data = json.loads(proc.stdout)
                        resolved_p = Path(str(data.get("resolved_path") or data.get("path") or ""))
                        if resolved_p.is_file():
                            bgm_info = (resolved_p.resolve(), 0.28)
                except Exception:  # noqa: BLE001
                    pass
        if bgm_info is None:
            brief_music = str(((assets.get("music") or {}).get("path")) or "").strip()
            if brief_music and Path(brief_music).is_file():
                bgm_info = (Path(brief_music).resolve(), 0.26)
        if bgm_info is None:
            style_id = str((brief.get("editing") or {}).get("skill") or "").strip()
            if style_id == "product-launch-kinetic":
                for base_dir in (ws_sfx_dir, engine_sfx_dir):
                    default_bed = base_dir / "default_ambient_bed.wav"
                    if default_bed.is_file():
                        # default_ambient_bed.wav 已预校准至约 -22 LUFS，直接 1.0 铺底
                        bgm_info = (default_bed.resolve(), 1.0)
                        break

    # 3. 可选 SFX 事件表 production/sfx-cues.json（无显式 path 时自动映射 runtime/sfx/<type>.wav）
    sfx_events: List[Tuple[Path, float, float]] = []
    sfx_file = production_dir / "sfx-cues.json"
    if sfx_file.is_file():
        raw_sfx = json.loads(sfx_file.read_text(encoding="utf-8"))
        cues = raw_sfx.get("cues") if isinstance(raw_sfx, dict) else raw_sfx
        if isinstance(cues, list):
            for cue in cues:
                if not isinstance(cue, dict):
                    continue
                resolved_sfx: Optional[Path] = None
                p_str = str(cue.get("path") or "").strip()
                if p_str:
                    cand = Path(p_str)
                    if cand.is_file():
                        resolved_sfx = cand.resolve()
                    elif (workspace_root / p_str).is_file():
                        resolved_sfx = (workspace_root / p_str).resolve()
                if resolved_sfx is None:
                    sfx_type = "".join(
                        ch for ch in str(cue.get("type") or "").strip().lower() if ch.isalnum() or ch == "_"
                    )
                    if sfx_type:
                        for base_dir in (ws_sfx_dir, engine_sfx_dir):
                            cand_wav = base_dir / f"{sfx_type}.wav"
                            if cand_wav.is_file():
                                resolved_sfx = cand_wav.resolve()
                                break
                if resolved_sfx is not None:
                    start_sec = max(0.0, float(cue.get("start_sec") or 0.0))
                    vol = float(cue.get("volume") if cue.get("volume") is not None else 0.8)
                    sfx_events.append((resolved_sfx, start_sec, vol))

    return voice_path, bgm_info, sfx_events


def mix_audio_tracks(
    workspace_root: Path,
    brief: Dict[str, Any],
    target_duration_sec: float,
    out_wav_path: Path,
) -> Tuple[Path, bool]:
    """统一 48kHz 立体声混音（旁白 + BGM + SFX），无任何音轨时自动补齐标准静音轨。"""
    voice_path, bgm_info, sfx_events = _discover_audio_sources(workspace_root, brief)
    has_real_audio = any([voice_path is not None, bgm_info is not None, len(sfx_events) > 0])

    if not has_real_audio:
        _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-t",
                f"{target_duration_sec:.3f}",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_wav_path),
            ]
        )
        return out_wav_path, False

    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner"]
    # 输入 0：精准时长的静音底轨，确保混音总时长与视频完全一致
    cmd += [
        "-f",
        "lavfi",
        "-t",
        f"{target_duration_sec:.3f}",
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=48000",
    ]
    filter_parts: List[str] = ["[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a_base]"]
    mix_labels: List[str] = ["[a_base]"]
    in_idx = 1

    has_voice = voice_path is not None
    has_bgm = bgm_info is not None

    if has_voice:
        cmd += ["-i", str(voice_path)]
        if has_bgm:
            # 将旁白分流一份作为侧链控制信号驱动 BGM 自动闪避（Ducking）
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS,asplit=2[a_voice][a_voice_sc]"
            )
        else:
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS[a_voice]"
            )
        mix_labels.append("[a_voice]")
        in_idx += 1

    if has_bgm and bgm_info is not None:
        bgm_path, bgm_vol = bgm_info
        cmd += ["-stream_loop", "-1", "-i", str(bgm_path)]
        fade_out_start = max(0.0, target_duration_sec - 0.6)
        if has_voice:
            # 旁白发声时平滑闪避压低 BGM，停顿间隙自动回升
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS,"
                f"volume={bgm_vol:.3f},afade=t=out:st={fade_out_start:.3f}:d=0.6[a_bgm_pre]"
            )
            filter_parts.append(
                "[a_bgm_pre][a_voice_sc]sidechaincompress=threshold=0.03:ratio=5.5:attack=25:release=320:makeup=1[a_bgm]"
            )
        else:
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS,"
                f"volume={bgm_vol:.3f},afade=t=out:st={fade_out_start:.3f}:d=0.6[a_bgm]"
            )
        mix_labels.append("[a_bgm]")
        in_idx += 1

    for sfx_i, (sfx_path, start_sec, vol) in enumerate(sfx_events):
        cmd += ["-i", str(sfx_path)]
        delay_ms = int(round(start_sec * 1000))
        lbl = f"a_sfx{sfx_i}"
        filter_parts.append(
            f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={vol:.3f},adelay={delay_ms}|{delay_ms},"
            f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS[{lbl}]"
        )
        mix_labels.append(f"[{lbl}]")
        in_idx += 1

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.72:attack=5:release=50:level=false[aout]"
    )
    cmd += [
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[aout]",
        "-t",
        f"{target_duration_sec:.3f}",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(out_wav_path),
    ]
    _run_cmd(cmd)
    return out_wav_path, True


def _has_valid_canonical_subtitles(canonical_path: Path) -> bool:
    if not canonical_path.is_file():
        return False
    try:
        doc = json.loads(canonical_path.read_text(encoding="utf-8"))
        status = ((doc.get("meta") or {}).get("status"))
        cues = doc.get("cues") or []
        return status == "OK" and isinstance(cues, list) and len(cues) > 0
    except Exception:  # noqa: BLE001
        return False


def _materialize_ass_file(
    canonical_path: Path,
    ass_out: Path,
    workflow_root: Path,
) -> Path:
    """优先调用现有 tools/canonical-to-external-ass.py 生成标准 ASS 字幕文件。"""
    tool_path = workflow_root / "tools" / "canonical-to-external-ass.py"
    if tool_path.is_file():
        _run_cmd(
            [
                sys.executable,
                str(tool_path),
                "--canonical",
                str(canonical_path),
                "--out",
                str(ass_out),
            ]
        )
        return ass_out

    raise FFmpegAssemblerError(f"未找到字幕转换工具: {tool_path}")


def render_standalone_mp4(
    workspace_root: Path,
    workflow_root: Path,
    brief: Dict[str, Any],
    video_timeline_path: Path,
    mixed_audio_path: Path,
    has_real_audio: bool,
    expected_duration_sec: float,
    work_dir: Path,
) -> RenderOutputResult:
    """执行音画合流、可选 ASS 字幕烧录并输出对齐的 final-render-contract.json。"""
    production_dir = resolve_production_dir(workspace_root)
    fmt = brief.get("format") or {}
    width = int(fmt.get("width") or 1080)
    height = int(fmt.get("height") or 1920)
    fps = float(fmt.get("fps") or 30)

    out_dir = Path(str((brief.get("media") or {}).get("output") or (workspace_root / "output"))).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = str((brief.get("output") or {}).get("filename") or "output_V1.mp4")
    final_mp4_path = out_dir / filename
    clean_master_path = work_dir / "clean_master.mp4"

    # 1. 合流生成 clean_master.mp4
    _run_cmd(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(video_timeline_path),
            "-i",
            str(mixed_audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-shortest",
            "-movflags",
            "+faststart",
            str(clean_master_path),
        ]
    )

    # 2. 检查权威字幕并烧录（支持通过 features.subtitles 或 delivery.burn_subtitles 显式关闭）
    features_sub = bool((brief.get("features") or {}).get("subtitles", True))
    delivery_burn = (brief.get("delivery") or {}).get("burn_subtitles")
    subtitles_enabled = features_sub and (True if delivery_burn is None else bool(delivery_burn))
    canonical_path = production_dir / "canonical-subtitle-cues.json"
    has_subtitles = subtitles_enabled and _has_valid_canonical_subtitles(canonical_path)
    ass_path: Optional[Path] = None

    if has_subtitles:
        ass_path = production_dir / "external-deliver.ass"
        _materialize_ass_file(canonical_path, ass_path, workflow_root)
        escaped_ass = escape_ffmpeg_filter_path(ass_path)
        _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-i",
                str(clean_master_path),
                "-vf",
                f"ass='{escaped_ass}'",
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
                "-r",
                f"{fps}",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                str(final_mp4_path),
            ]
        )
    else:
        shutil.copy2(clean_master_path, final_mp4_path)

    # 3. 写入对齐 R2 FINAL_ARTIFACT_GATE 契约的 final-render-contract.json
    probe_sum = summarize_ffprobe(final_mp4_path)
    contract_path = production_dir / "final-render-contract.json"
    contract_doc: Dict[str, Any] = {
        "schema_version": 1,
        "deliver_authority": "final_mp4_burned",
        "renderer_route": "external_ass" if has_subtitles else "ffmpeg_standalone",
        "render_source_timeline": "ffmpeg_standalone_assembly",
        "clean_master_path": str(clean_master_path) if has_subtitles else None,
        "final_artifact_path": str(final_mp4_path),
        "subtitle_materialization": "external_ass_burnin" if has_subtitles else "na",
        "burnin_method": "ffmpeg_libass_standalone" if has_subtitles else "none",
        "resolve_subtitle_export_mode": None,
        "sidecar_subtitle_paths": [],
        "expected_resolution": {"width": width, "height": height},
        "expected_fps": fps,
        "expected_duration_seconds": round(expected_duration_sec, 3),
        "canonical_subtitle_cues_path": str(canonical_path) if has_subtitles else None,
        "backend": "ffmpeg",
        "has_real_audio": has_real_audio,
    }
    contract_path.write_text(json.dumps(contract_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return RenderOutputResult(
        final_mp4_path=final_mp4_path,
        clean_master_path=clean_master_path,
        contract_path=contract_path,
        ass_path=ass_path,
        has_subtitles=has_subtitles,
        has_real_audio=has_real_audio,
        expected_duration_sec=expected_duration_sec,
        width=width,
        height=height,
        fps=fps,
        ffprobe_summary=probe_sum,
    )
