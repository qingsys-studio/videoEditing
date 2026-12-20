"""L2 音频层：TimingGrid 单一时间基准构建器（含静音呼吸窗鼓点磁吸护栏与帧精确对齐）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from engine.contracts.audio_models import TimingGrid, TimingGridAnchor
from engine.storage.atomic_io import atomic_write_json, safe_read_json


def _quantize_frame(sec: float, fps: float) -> float:
    if fps <= 0:
        return round(sec, 4)
    return round(round(sec * fps) / fps, 4)


def _find_snapped_beat(
    raw_cut: float,
    beats: Sequence[float],
    *,
    win_lo: float,
    win_hi: float,
    snap_window_sec: float,
) -> Optional[float]:
    """仅在合法静音呼吸区间 [win_lo, win_hi] 且距离 raw_cut <= snap_window_sec 内寻找最近重鼓点。"""
    if win_hi <= win_lo or not beats:
        return None
    best: Optional[float] = None
    best_dist = snap_window_sec + 1e-9
    for b in beats:
        if b < win_lo or b > win_hi:
            continue
        dist = abs(b - raw_cut)
        if dist <= snap_window_sec and dist < best_dist:
            best_dist = dist
            best = float(b)
    return best


def build_timing_grid(
    segments: Sequence[Dict[str, Any]],
    beat_timestamps: Sequence[float],
    *,
    run_id: str,
    fps: float = 24.0,
    snap_window_sec: float = 0.25,
    speech_guard_sec: float = 0.05,
) -> TimingGrid:
    """基于语音起止与 BGM 鼓点生成单一时间基准（严格杜绝切进上一句台词尾音）。

    每个 segment 字典应包含：
      - cut_id, beat_id
      - raw_start_sec, raw_end_sec（自然规划起止）
      - speech_start_sec, speech_end_sec（可选；无语音时默认与 raw_start/raw_start 相同）
    """
    n = len(segments)
    if n == 0:
        return TimingGrid(run_id=run_id, fps=fps, total_duration_sec=0.0, anchors=[], beat_timestamps=list(beat_timestamps))

    sorted_beats = sorted(float(b) for b in beat_timestamps if float(b) >= 0.0)
    boundaries: List[float] = [_quantize_frame(float(segments[0].get("raw_start_sec") or 0.0), fps)]
    snapped_flags: List[bool] = []
    snapped_vals: List[Optional[float]] = []

    for idx in range(n):
        seg = segments[idx]
        raw_end = float(seg.get("raw_end_sec") or (boundaries[-1] + 2.0))
        sp_end = float(seg.get("speech_end_sec") if seg.get("speech_end_sec") is not None else boundaries[-1])

        if idx < n - 1:
            next_seg = segments[idx + 1]
            next_sp_start = float(
                next_seg.get("speech_start_sec")
                if next_seg.get("speech_start_sec") is not None
                else next_seg.get("raw_start_sec") or raw_end
            )
            # 静音呼吸窗硬护栏：[speech_end + 0.05s, next_speech_start - 0.05s]
            win_lo = max(boundaries[-1] + 0.4, sp_end + speech_guard_sec)
            win_hi = next_sp_start - speech_guard_sec
            snapped = _find_snapped_beat(
                raw_end,
                sorted_beats,
                win_lo=win_lo,
                win_hi=win_hi,
                snap_window_sec=snap_window_sec,
            )
            if snapped is not None:
                chosen = _quantize_frame(snapped, fps)
                # 量化后再做一次护栏兜底，防止帧取整越界
                if win_lo <= chosen <= win_hi:
                    boundaries.append(chosen)
                    snapped_flags.append(True)
                    snapped_vals.append(chosen)
                    continue
        chosen = _quantize_frame(max(boundaries[-1] + 0.4, raw_end), fps)
        boundaries.append(chosen)
        snapped_flags.append(False)
        snapped_vals.append(None)

    anchors: List[TimingGridAnchor] = []
    for idx, seg in enumerate(segments):
        st = boundaries[idx]
        ed = boundaries[idx + 1]
        sp_st = float(seg.get("speech_start_sec") if seg.get("speech_start_sec") is not None else st)
        sp_ed = float(seg.get("speech_end_sec") if seg.get("speech_end_sec") is not None else st)
        anchors.append(
            TimingGridAnchor(
                cut_id=str(seg.get("cut_id") or f"S{idx + 1:02d}"),
                beat_id=str(seg.get("beat_id") or f"B{idx + 1:02d}"),
                start_sec=st,
                end_sec=ed,
                speech_start_sec=sp_st,
                speech_end_sec=sp_ed,
                snapped_to_beat=snapped_flags[idx],
                snapped_beat_sec=snapped_vals[idx],
            )
        )

    return TimingGrid(
        run_id=run_id,
        fps=fps,
        total_duration_sec=boundaries[-1],
        anchors=anchors,
        beat_timestamps=sorted_beats,
    )


def save_timing_grid(run_dir: Path, grid: TimingGrid) -> Path:
    path = Path(run_dir).resolve() / "timing-grid.json"
    atomic_write_json(path, grid.to_dict())
    return path


def load_timing_grid(run_dir: Path) -> Optional[Dict[str, Any]]:
    raw = safe_read_json(Path(run_dir).resolve() / "timing-grid.json", default=None)
    return raw if isinstance(raw, dict) else None
