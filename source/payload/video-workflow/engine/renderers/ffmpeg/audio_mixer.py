"""48kHz 立体声多轨混音（旁白 + 预衰减/Ducking BGM + 物理音效 + 静音兜底）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import json

from engine.renderers.ffmpeg.binaries import _run_cmd, ensure_ffmpeg_tools
from engine.storage.run_store import resolve_effective_work_dir

def _discover_audio_sources(
    workspace_root: Path,
    brief: Dict[str, Any],
) -> Tuple[Optional[Path], Optional[Tuple[Path, float]], List[Tuple[Path, float, float]]]:
    """发现旁白音轨、BGM 音轨(path, volume)与可选 sfx-cues.json 事件列表(path, start_sec, volume)。"""
    production_dir = resolve_effective_work_dir(workspace_root)
    assets = brief.get("assets") or {}
    features = brief.get("features") or {}

    # 1. 旁白音轨（优先 brief 显式绑定，其次当前 Run 隔离目录下的 tts-narration.wav，再回退 media-audit）
    voice_path: Optional[Path] = None
    brief_voice = str(((assets.get("voice") or {}).get("path")) or "").strip()
    run_tts_wav = production_dir / "tts-narration.wav"
    if brief_voice and Path(brief_voice).is_file():
        voice_path = Path(brief_voice).resolve()
    elif run_tts_wav.is_file():
        voice_path = run_tts_wav.resolve()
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

    # 2. BGM 音轨（支持显式关闭 / brief.audio 指定路径或曲目 ID / 内置 4 情绪曲库自动路由）
    bgm_info: Optional[Tuple[Path, float]] = None
    audio_cfg = brief.get("audio") if isinstance(brief.get("audio"), dict) else {}
    engine_sfx_dir = Path(__file__).resolve().parents[3] / "runtime" / "sfx"
    engine_music_dir = Path(__file__).resolve().parents[3] / "runtime" / "music"
    ws_sfx_dir = workspace_root / "video-workflow" / "runtime" / "sfx"
    if features.get("background_music", True) and not bool(audio_cfg.get("bgm_disabled", False)):
        explicit_bgm = str(audio_cfg.get("bgm_path") or "").strip()
        if explicit_bgm and Path(explicit_bgm).is_file():
            bgm_info = (Path(explicit_bgm).resolve(), 0.52)
        if bgm_info is None:
            for bed_name in ("music-bed.wav", "music-bed.mp3", "music-bed.m4a"):
                bed_path = production_dir / bed_name
                if bed_path.is_file():
                    bgm_info = (bed_path.resolve(), 1.0)
                    break
        if bgm_info is None:
            brief_music = str(((assets.get("music") or {}).get("path")) or "").strip()
            if brief_music and Path(brief_music).is_file():
                bgm_info = (Path(brief_music).resolve(), 0.50)
        if bgm_info is None:
            req_track = str(audio_cfg.get("bgm_track_id") or "").strip()
            fx_raw = str((brief.get("editing") or {}).get("fx_style") or "").lower()
            default_id = req_track or (
                "anime_upbeat_spark" if ("anime" in fx_raw or "kids" in fx_raw)
                else "editorial_piano_warm" if "lifestyle" in fx_raw
                else "tech_pulse_drive" if ("tech" in fx_raw or "industrial" in fx_raw)
                else "lofi_whiteboard_calm"
            )
            cand_music = engine_music_dir / f"{default_id}.wav"
            if cand_music.is_file():
                bgm_info = (cand_music.resolve(), 0.72)
        if bgm_info is None:
            style_id = str((brief.get("editing") or {}).get("skill") or "").strip()
            if style_id == "product-launch-kinetic":
                for base_dir in (ws_sfx_dir, engine_sfx_dir):
                    default_bed = base_dir / "default_ambient_bed.wav"
                    if default_bed.is_file():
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
        fade_out_start = max(0.0, target_duration_sec - 0.8)
        # BGM 独立响度校准：不让 SFX 瞬态峰值拖垮 BGM 增益；无旁白时饱满 -15 LUFS，有旁白时温和 -20 LUFS
        target_bgm_i = -20.5 if has_voice else -15.5
        bgm_gain = max(0.35, min(1.15, bgm_vol))
        if has_voice:
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS,"
                f"loudnorm=I={target_bgm_i:.1f}:TP=-3.0:LRA=8.0,volume={bgm_gain:.3f},"
                f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_start:.3f}:d=0.8[a_bgm_pre]"
            )
            filter_parts.append(
                "[a_bgm_pre][a_voice_sc]sidechaincompress=threshold=0.12:ratio=1.7:attack=40:release=420:makeup=1.25[a_bgm]"
            )
        else:
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_duration_sec:.3f},asetpts=PTS-STARTPTS,"
                f"loudnorm=I={target_bgm_i:.1f}:TP=-3.0:LRA=8.0,volume={bgm_gain:.3f},"
                f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_start:.3f}:d=0.8[a_bgm]"
            )
        mix_labels.append("[a_bgm]")
        in_idx += 1

    # SFX 按时间排序并做 0.18s 窗口去重限流，防止多个音效堆在 0 秒重叠核爆打压全片动态
    dedup_sfx: List[Tuple[Path, float, float]] = []
    last_sfx_t = -1.0
    for sfx_path, start_sec, vol in sorted(sfx_events, key=lambda x: x[1]):
        if start_sec - last_sfx_t < 0.18:
            continue
        last_sfx_t = start_sec
        capped_vol = min(0.38, max(0.08, vol * 0.45))
        dedup_sfx.append((sfx_path, start_sec, capped_vol))

    for sfx_i, (sfx_path, start_sec, vol) in enumerate(dedup_sfx):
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

    # 总轨仅做透明真峰值限幅（严禁再对混合后总轨做单遍动态 loudnorm，彻底根治 BGM 中后段被压死）
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.78:attack=5:release=60:level=false[aout]"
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


