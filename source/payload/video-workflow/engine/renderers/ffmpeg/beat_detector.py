"""纯标准库 BGM 节拍检测器（beat_detector）：
基于 WAV 音频短时 RMS 能量包络峰值检测，零第三方依赖，为 MotionStudio 提供真实毫秒级音乐节拍点。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional
import math
import struct
import wave


def detect_wav_beats(
    wav_path: Optional[Path],
    *,
    total_duration_sec: float = 30.0,
    fallback_bpm: int = 118,
) -> Dict[str, object]:
    """返回 {'beat_times_sec': [...], 'bgm_bpm': int, 'source': 'wav_onset' | 'bpm_fallback'}。"""
    total_dur = max(2.0, float(total_duration_sec or 30.0))
    if wav_path is None or not wav_path.is_file() or wav_path.suffix.lower() != ".wav":
        return _fallback_grid(total_dur, fallback_bpm)

    try:
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            n_frames = wf.getnframes()
            if sampwidth != 2 or framerate <= 0 or n_frames <= 0:
                return _fallback_grid(total_dur, fallback_bpm)
            # 最多分析前 24 秒（内置循环 BGM 足够覆盖完整乐句）
            read_frames = min(n_frames, int(framerate * 24.0))
            raw = wf.readframes(read_frames)
    except Exception:  # noqa: BLE001
        return _fallback_grid(total_dur, fallback_bpm)

    step_sec = 0.05
    win_frames = max(1, int(framerate * step_sec))
    total_samples = len(raw) // 2
    stride = max(1, n_channels)
    energies: List[float] = []

    idx = 0
    step_samples = win_frames * stride
    while idx + step_samples <= total_samples:
        acc = 0.0
        cnt = 0
        # 轻量下采样加速 4x，不丢低频鼓点包络
        for s in range(idx, idx + step_samples, stride * 4):
            val = struct.unpack_from("<h", raw, s * 2)[0] / 32768.0
            acc += val * val
            cnt += 1
        energies.append(math.sqrt(acc / max(1, cnt)))
        idx += step_samples

    if len(energies) < 10:
        return _fallback_grid(total_dur, fallback_bpm)

    base_beats: List[float] = []
    min_gap_sec = 0.34
    last_beat = -1.0
    for i in range(2, len(energies) - 2):
        lo = max(0, i - 6)
        hi = min(len(energies), i + 7)
        local_avg = sum(energies[lo:hi]) / max(1, hi - lo)
        cur = energies[i]
        if cur > local_avg * 1.28 and cur >= energies[i - 1] and cur >= energies[i + 1]:
            t = round(i * step_sec, 3)
            if t - last_beat >= min_gap_sec:
                base_beats.append(t)
                last_beat = t

    if len(base_beats) < 3:
        return _fallback_grid(total_dur, fallback_bpm)

    loop_len = max(1.0, len(energies) * step_sec)
    # 估算真实 BPM
    diffs = [base_beats[i + 1] - base_beats[i] for i in range(len(base_beats) - 1)]
    diffs.sort()
    median_gap = diffs[len(diffs) // 2] if diffs else 0.5
    est_bpm = max(72, min(168, int(round(60.0 / max(0.25, median_gap)))))

    # 平铺扩展至整条视频时长
    expanded: List[float] = []
    cycle = 0
    while cycle * loop_len < total_dur + 1.0:
        offset = cycle * loop_len
        for bt in base_beats:
            t_abs = round(bt + offset, 3)
            if t_abs <= total_dur + 0.5:
                expanded.append(t_abs)
        cycle += 1

    return {"beat_times_sec": expanded[:240], "bgm_bpm": est_bpm, "source": "wav_onset"}


def _fallback_grid(total_dur: float, bpm: int) -> Dict[str, object]:
    step = 60.0 / max(60, min(180, bpm))
    beats: List[float] = []
    t = 0.0
    while t <= total_dur + 0.5 and len(beats) < 240:
        beats.append(round(t, 3))
        t += step
    return {"beat_times_sec": beats, "bgm_bpm": bpm, "source": "bpm_fallback"}
