"""L2 音频层：毫秒级零 numpy 鼓点检测器（FFmpeg 低通滤波 + 1000Hz 降采样 + 短时能量包络峰值）。"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence
import statistics
import struct
import subprocess

from engine.contracts.audio_models import BeatTrackInfo


def detect_beats_from_pcm_samples(
    samples: Sequence[int],
    *,
    sample_rate_hz: int = 1000,
    window_ms: int = 50,
    min_gap_sec: float = 0.28,
    threshold_ratio: float = 1.45,
) -> tuple[float, List[float]]:
    """纯 Python 标准库对低通降采样 PCM 计算短时能量包络峰值与 BPM（毫秒级，零 numpy）。"""
    win = max(8, int(sample_rate_hz * window_ms / 1000))
    n = len(samples)
    if n < win * 3:
        return 0.0, []

    energies: List[float] = []
    times: List[float] = []
    step = max(4, win // 2)
    for start in range(0, n - win + 1, step):
        seg = samples[start : start + win]
        acc = 0.0
        for v in seg:
            acc += float(v) * float(v)
        energies.append(acc / win)
        times.append((start + win * 0.5) / sample_rate_hz)

    if len(energies) < 5:
        return 0.0, []

    # 计算短时能量正增量（Onset Flux），对底鼓瞬态更敏感
    flux: List[float] = [0.0]
    for i in range(1, len(energies)):
        diff = energies[i] - energies[i - 1]
        flux.append(diff if diff > 0.0 else 0.0)

    positive_flux = [x for x in flux if x > 0.0]
    if not positive_flux:
        return 0.0, []
    global_floor = statistics.median(positive_flux) * 0.6

    beats: List[float] = []
    last_beat = -min_gap_sec * 2.0
    local_half = 8
    for i in range(1, len(flux) - 1):
        val = flux[i]
        if val <= global_floor:
            continue
        if val < flux[i - 1] or val < flux[i + 1]:
            continue
        lo = max(0, i - local_half)
        hi = min(len(flux), i + local_half + 1)
        local_avg = sum(flux[lo:hi]) / max(1, hi - lo)
        if val >= local_avg * threshold_ratio and (times[i] - last_beat) >= min_gap_sec:
            beats.append(round(times[i], 4))
            last_beat = times[i]

    bpm = 0.0
    if len(beats) >= 2:
        intervals = [beats[i] - beats[i - 1] for i in range(1, len(beats)) if 0.25 <= (beats[i] - beats[i - 1]) <= 1.5]
        if intervals:
            med_gap = statistics.median(intervals)
            if med_gap > 0:
                bpm = round(60.0 / med_gap, 2)
    return bpm, beats


def detect_bgm_beats(
    audio_path: Path,
    *,
    ffmpeg_bin: Optional[str] = "ffmpeg",
    sample_rate_hz: int = 1000,
    lowpass_hz: int = 180,
) -> BeatTrackInfo:
    """调用内置 FFmpeg 将 BGM 低通滤波（180Hz）并降采样至 1000Hz 单声道 PCM，毫秒级提取鼓点。"""
    src = Path(audio_path).resolve()
    if not src.is_file() or not ffmpeg_bin:
        return BeatTrackInfo(source_audio=str(src), bpm=0.0, sample_rate_hz=sample_rate_hz, beat_timestamps=[])

    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-vn",
        "-af",
        f"lowpass=f={int(lowpass_hz)}",
        "-ac",
        "1",
        "-ar",
        str(int(sample_rate_hz)),
        "-f",
        "s16le",
        "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, check=False, timeout=20)
    except Exception:  # noqa: BLE001
        return BeatTrackInfo(source_audio=str(src), bpm=0.0, sample_rate_hz=sample_rate_hz, beat_timestamps=[])

    raw = proc.stdout or b""
    count = len(raw) // 2
    if proc.returncode != 0 or count < 100:
        return BeatTrackInfo(source_audio=str(src), bpm=0.0, sample_rate_hz=sample_rate_hz, beat_timestamps=[])

    samples = struct.unpack(f"<{count}h", raw[: count * 2])
    bpm, beats = detect_beats_from_pcm_samples(samples, sample_rate_hz=sample_rate_hz)
    return BeatTrackInfo(
        source_audio=str(src),
        bpm=bpm,
        sample_rate_hz=sample_rate_hz,
        beat_timestamps=beats,
    )
