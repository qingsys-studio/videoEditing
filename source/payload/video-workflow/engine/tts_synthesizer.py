"""Stage 2.5 全自动神经语音 TTS 配音与音画时间轴反向对齐引擎。

职责：
1. 读取 edit-blueprint.yaml 中每幕的 narration_text。
2. 按优先级合成语音：edge-tts (zh-CN-YunxiNeural) -> Windows SAPI5 -> 离线语速估算回退。
3. 测量每幕真实语音时长，加上前后呼吸留白反向校准该幕镜头总时长，回写 edit-blueprint.yaml。
4. 拼接生成 48kHz 立体声主旁白 production/tts-narration.wav，并输出符合
   canonical-subtitle-cue-list.schema.json 的 production/canonical-subtitle-cues.json。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import copy
import json
import os
import shutil
import subprocess
import sys

import yaml

from engine.ffmpeg_assembler import probe_media, resolve_media_binary
from engine.state_machine import resolve_production_dir, utc_now_iso
from engine.storage.atomic_io import atomic_write_json
from engine.storage.run_store import resolve_effective_work_dir, save_aligned_timeline


DEFAULT_EDGE_VOICE = "zh-CN-YunxiNeural"
LEAD_IN_PADDING_SEC = 0.15
TAIL_BREATH_PADDING_SEC = 0.35


@dataclass
class BeatVoiceSegment:
    beat_id: str
    narration_text: str
    wav_path: Path
    speech_duration_sec: float
    allocated_duration_sec: float
    timeline_start_sec: float
    engine_used: str


@dataclass
class TTSSynthesisResult:
    narration_wav_path: Path
    canonical_cues_path: Path
    blueprint_path: Path
    segments: List[BeatVoiceSegment]
    total_duration_sec: float
    engine_used: str


def _build_word_timings(text: str, start_sec: float, end_sec: float) -> List[Dict[str, Any]]:
    """按有效字词权重将句子时间窗精准切分为词级时间片（供 2D 逐词高亮卡点字幕消费）。"""
    clean = " ".join((text or "").strip().split())
    if not clean:
        return []
    tokens: List[str] = []
    buf = ""
    for ch in clean:
        if ch.isascii() and (ch.isalnum() or ch in "._-"):
            buf += ch
        else:
            if buf:
                tokens.append(buf)
                buf = ""
            if not ch.isspace():
                tokens.append(ch)
    if buf:
        tokens.append(buf)
    if not tokens:
        return []
    weights = [0.35 if t in "，。、；：！？,.!?;:" else max(1.0, len(t) * 0.55) for t in tokens]
    total_w = sum(weights) or 1.0
    span = max(0.2, end_sec - start_sec)
    cur = start_sec
    out: List[Dict[str, Any]] = []
    for tok, w in zip(tokens, weights):
        seg = span * (w / total_w)
        out.append({"text": tok, "start": round(cur, 3), "end": round(cur + seg, 3)})
        cur += seg
    return out


def _wrap_caption_lines(text: str, max_chars_per_line: int = 16) -> List[str]:
    """将单幕短句口播安全拆分为最多 2 行可读字幕。"""
    clean = " ".join(text.strip().split())
    if len(clean) <= max_chars_per_line:
        return [clean]
    # 优先在中文标点处断行
    for sep in ("，", "。", "、", "；", "：", " ", ","):
        idx = clean.find(sep, max(4, len(clean) // 3), min(len(clean) - 2, max_chars_per_line + 4))
        if idx > 0:
            line1 = clean[: idx + (0 if sep == " " else 1)].strip()
            line2 = clean[idx + 1 :].strip()
            if line1 and line2:
                return [line1, line2]
    mid = len(clean) // 2
    return [clean[:mid].strip(), clean[mid:].strip()]


def _run_cmd(cmd: List[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _measure_audio_duration(path: Path) -> float:
    try:
        info = probe_media(path)
        dur = float((info.get("format") or {}).get("duration") or 0.0)
        if dur > 0:
            return round(dur, 3)
    except Exception:  # noqa: BLE001
        pass
    return 0.0


def _ffmpeg_bin() -> Optional[str]:
    return resolve_media_binary("ffmpeg") or shutil.which("ffmpeg")


def _trim_silence_and_measure(raw_in: Path, out_wav: Path) -> Optional[float]:
    """转为 48kHz 立体声 WAV 并裁剪首尾多余静音，随后用 ffprobe 精确测量真实语音时长。"""
    ff = _ffmpeg_bin()
    if not ff:
        return None
    trim_filter = (
        "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,"
        "areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse"
    )
    r_trim = _run_cmd(
        [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_in), "-af", trim_filter, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)]
    )
    dur = _measure_audio_duration(out_wav) if (r_trim.returncode == 0 and out_wav.is_file()) else 0.0
    if dur < 0.15:
        # 极端静音或极短句回退不裁静音直接转码
        r_raw = _run_cmd(
            [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_in), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)]
        )
        if r_raw.returncode != 0 or not out_wav.is_file():
            return None
        dur = _measure_audio_duration(out_wav)
    return dur if dur > 0 else None


def _synthesize_with_edge_tts(text: str, out_wav: Path, voice: str) -> Optional[float]:
    edge_bin = shutil.which("edge-tts")
    tmp_mp3 = out_wav.with_suffix(".mp3")
    if edge_bin:
        cmd = [edge_bin, "--voice", voice, "--text", text, "--write-media", str(tmp_mp3)]
    else:
        probe_mod = _run_cmd([sys.executable, "-c", "import edge_tts"])
        if probe_mod.returncode != 0:
            return None
        cmd = [sys.executable, "-m", "edge_tts", "--voice", voice, "--text", text, "--write-media", str(tmp_mp3)]

    r = _run_cmd(cmd, timeout=45)
    if r.returncode != 0 or not tmp_mp3.is_file():
        return None
    dur = _trim_silence_and_measure(tmp_mp3, out_wav)
    try:
        tmp_mp3.unlink(missing_ok=True)
    except OSError:
        pass
    return dur


def _synthesize_with_windows_sapi(text: str, out_wav: Path) -> Optional[float]:
    """Windows 原生 SAPI5 离线语音合成回退（零外部 pip 依赖）。"""
    if os.name != "nt" or shutil.which("powershell.exe") is None:
        return None
    raw_wav = out_wav.with_suffix(".sapi.wav")
    escaped_text = text.replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; "
        f"$s.SetOutputToWaveFile('{raw_wav}'); "
        f"$s.Speak('{escaped_text}'); "
        "$s.Dispose();"
    )
    r = _run_cmd(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script], timeout=30)
    if r.returncode != 0 or not raw_wav.is_file() or raw_wav.stat().st_size < 1024:
        return None

    if _ffmpeg_bin():
        dur = _trim_silence_and_measure(raw_wav, out_wav)
        try:
            raw_wav.unlink(missing_ok=True)
        except OSError:
            pass
        return dur
    raw_wav.replace(out_wav)
    dur = _measure_audio_duration(out_wav)
    return dur if dur > 0 else None


def _synthesize_silence_fallback(text: str, out_wav: Path) -> float:
    """无 TTS 后端时的确定性语速估算回退（约 4.5 字/秒）。"""
    est_dur = round(max(1.2, len(text.strip()) / 4.5), 3)
    ff = _ffmpeg_bin()
    if ff:
        _run_cmd(
            [ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000", "-t", f"{est_dur:.3f}", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)]
        )
    return est_dur


def _synthesize_single_beat(text: str, out_wav: Path, voice: str) -> Tuple[float, str]:
    dur = _synthesize_with_edge_tts(text, out_wav, voice)
    if dur is not None:
        return dur, f"edge-tts:{voice}"
    dur_sapi = _synthesize_with_windows_sapi(text, out_wav)
    if dur_sapi is not None:
        return dur_sapi, "windows-sapi5"
    return _synthesize_silence_fallback(text, out_wav), "estimated-fallback"


def run_tts_and_timeline_align(
    workspace_root: Path,
    brief: Dict[str, Any],
    blueprint: Dict[str, Any],
    voice: Optional[str] = None,
    run_dir: Optional[Path] = None,
) -> Optional[TTSSynthesisResult]:
    """为包含 narration_text 的蓝图合成配音、反向校准镜头时长并输出至独立 timeline-aligned.yaml（不篡改 blueprint.yaml）。"""
    production_dir = Path(run_dir).resolve() if run_dir is not None else resolve_effective_work_dir(workspace_root)
    blueprint = copy.deepcopy(blueprint)
    beats = blueprint.get("beats") or []
    shots = ((blueprint.get("assembly_plan") or {}).get("shots") or [])

    voiced_beats = [
        b for b in beats if isinstance(b, dict) and isinstance(b.get("narration_text"), str) and b["narration_text"].strip()
    ]
    if not voiced_beats or not shots:
        return None

    # 若已有 Frozen 人工旁白或用户上传的真人干声且文件真实存在，不覆盖真人声音
    voice_cfg = (brief.get("assets") or {}).get("voice") or {}
    if voice_cfg.get("path") and Path(str(voice_cfg["path"])).is_file():
        if voice_cfg.get("frozen") or str(voice_cfg.get("source") or "") in ("uploaded_human", "local_library"):
            return None

    tts_dir = production_dir / "_tts_segments"
    tts_dir.mkdir(parents=True, exist_ok=True)
    settings_voice = ""
    settings_path = Path(__file__).resolve().parent.parent / "runtime" / "studio-settings.yaml"
    if settings_path.is_file():
        try:
            st_doc = yaml.safe_load(settings_path.read_text(encoding="utf-8")) or {}
            settings_voice = str(st_doc.get("tts_voice") or "").strip()
        except Exception:  # noqa: BLE001
            settings_voice = ""
    voice_name = (voice or os.environ.get("VEW_TTS_VOICE") or settings_voice or DEFAULT_EDGE_VOICE).strip()

    # 按 beat_id 归组 shots
    shots_by_beat: Dict[str, List[Dict[str, Any]]] = {}
    for s in shots:
        if isinstance(s, dict):
            bid = str(s.get("beat_id") or "")
            shots_by_beat.setdefault(bid, []).append(s)

    segments: List[BeatVoiceSegment] = []
    cues: List[Dict[str, Any]] = []
    cur_t = 0.0
    used_engines: set[str] = set()

    for idx, beat in enumerate(beats):
        if not isinstance(beat, dict):
            continue
        bid = str(beat.get("beat_id") or f"B{idx + 1:02d}")
        beat_shots = shots_by_beat.get(bid, [])
        if not beat_shots:
            continue

        narration = str(beat.get("narration_text") or "").strip()
        orig_beat_dur = sum(
            float(s.get("timeline_duration_sec") or s.get("duration_sec") or 2.0) for s in beat_shots
        )

        if narration:
            seg_wav = tts_dir / f"{bid}.wav"
            speech_dur, eng = _synthesize_single_beat(narration, seg_wav, voice_name)
            used_engines.add(eng)
            target_beat_dur = round(max(1.6, speech_dur + LEAD_IN_PADDING_SEC + TAIL_BREATH_PADDING_SEC), 3)

            # 按原比例反向缩放该幕下的所有镜头时长，确保音画严丝合缝
            if orig_beat_dur > 0:
                ratio = target_beat_dur / orig_beat_dur
                allocated_sum = 0.0
                for si, sh in enumerate(beat_shots):
                    old_d = float(sh.get("timeline_duration_sec") or sh.get("duration_sec") or 2.0)
                    if si == len(beat_shots) - 1:
                        new_d = round(max(1.0, target_beat_dur - allocated_sum), 3)
                    else:
                        new_d = round(max(1.0, old_d * ratio), 3)
                    sh["timeline_duration_sec"] = new_d
                    sh["duration_sec"] = new_d
                    allocated_sum += new_d
                actual_beat_dur = round(allocated_sum, 3)
            else:
                actual_beat_dur = target_beat_dur

            speech_start = round(cur_t + LEAD_IN_PADDING_SEC, 3)
            speech_end = round(speech_start + speech_dur, 3)
            lines = _wrap_caption_lines(narration)
            cues.append(
                {
                    "cue_id": f"C{len(cues) + 1:03d}",
                    "start": speech_start,
                    "end": speech_end,
                    "text": narration,
                    "lines": lines,
                    "words": _build_word_timings(narration, speech_start, speech_end),
                    "confidence": 1.0,
                    "source_span_ids": [bid],
                    "text_authority": "frozen_script",
                }
            )
            segments.append(
                BeatVoiceSegment(
                    beat_id=bid,
                    narration_text=narration,
                    wav_path=seg_wav,
                    speech_duration_sec=speech_dur,
                    allocated_duration_sec=actual_beat_dur,
                    timeline_start_sec=round(cur_t, 3),
                    engine_used=eng,
                )
            )
            cur_t += actual_beat_dur
        else:
            cur_t += orig_beat_dur

    total_dur = round(cur_t, 3)
    narration_wav = production_dir / "tts-narration.wav"

    # 使用 FFmpeg（优先内置便携版）按精确全局时间轴拼接所有幕语音为整条 48kHz 立体声主旁白
    valid_segs = [s for s in segments if s.wav_path.is_file()]
    ff = _ffmpeg_bin()
    if valid_segs and ff:
        cmd = [
            ff,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-t",
            f"{total_dur:.3f}",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
        ]
        fparts = ["[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0]"]
        labels = ["[a0]"]
        for i, seg in enumerate(valid_segs, start=1):
            cmd += ["-i", str(seg.wav_path)]
            delay_ms = int(round((seg.timeline_start_sec + LEAD_IN_PADDING_SEC) * 1000))
            fparts.append(
                f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[a{i}]"
            )
            labels.append(f"[a{i}]")
        fparts.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[aout]"
        )
        cmd += [
            "-filter_complex",
            ";".join(fparts),
            "-map",
            "[aout]",
            "-t",
            f"{total_dur:.3f}",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(narration_wav),
        ]
        _run_cmd(cmd, timeout=90)

    # 写入独立的 timeline-aligned.yaml，绝不原位篡改已审批的 blueprint.yaml
    bp_path = save_aligned_timeline(production_dir, blueprint)

    # 写出符合 R1 Schema 的 canonical-subtitle-cues.json（使用原子写）
    full_text = "\n".join(s.narration_text for s in segments)
    cues_path = production_dir / "canonical-subtitle-cues.json"
    atomic_write_json(
        cues_path,
        {
            "schema_version": 1,
            "pipeline_id": "subtitle.authority_alignment_v1",
            "frozen_script": {
                "authority": "frozen_script",
                "source_path": str(bp_path),
                "normalized_text": full_text,
            },
            "meta": {
                "status": "OK",
                "text_authority": "frozen_script",
                "alignment": {
                    "method": "tts_beat_exact_synthesis",
                    "generated_at": utc_now_iso(),
                    "engines": sorted(used_engines),
                },
            },
            "cues": cues,
        },
    )

    return TTSSynthesisResult(
        narration_wav_path=narration_wav,
        canonical_cues_path=cues_path,
        blueprint_path=bp_path,
        segments=segments,
        total_duration_sec=total_dur,
        engine_used=",".join(sorted(used_engines)) if used_engines else "none",
    )
