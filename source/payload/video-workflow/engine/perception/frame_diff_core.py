"""L2 感知层：纯数学抗噪帧差、64x36 网格连通块聚类、滚动/切页区分与临界阻尼聚焦轨迹。"""

from __future__ import annotations

from collections import deque
from typing import List, Optional, Sequence, Tuple

from engine.contracts.perception_models import (
    FocusTrajectoryPoint,
    FrameDiffSample,
    SegmentRecommendation,
    SequenceFrameAnalysis,
)

GRID_W = 64
GRID_H = 36
EDGE_MASK_RATIO = 0.03
PIXEL_DIFF_THRESHOLD = 16
MIN_CLUSTER_AREA_RATIO = 0.015
STATIC_RATIO_THRESHOLD = 0.01
LARGE_CHANGE_THRESHOLD = 0.45
SCROLL_MIN_CONSECUTIVE_FRAMES = 3


def _compute_grid_activity(
    prev_frame: bytes,
    curr_frame: bytes,
    width: int,
    height: int,
    grid_w: int = GRID_W,
    grid_h: int = GRID_H,
) -> Tuple[List[List[bool]], float]:
    """将相邻灰度帧映射到 64x36 网格，屏蔽顶底 3% 状态栏噪点，返回活跃网格与总变化比例。"""
    y_min_valid = int(height * EDGE_MASK_RATIO)
    y_max_valid = max(y_min_valid + 1, int(height * (1.0 - EDGE_MASK_RATIO)))

    cell_w = max(1, width // grid_w)
    cell_h = max(1, height // grid_h)
    active: List[List[bool]] = [[False] * grid_w for _ in range(grid_h)]
    valid_cells = 0
    changed_cells = 0

    for gy in range(grid_h):
        py0 = gy * cell_h
        py1 = min(height, py0 + cell_h)
        if py1 <= y_min_valid or py0 >= y_max_valid:
            continue
        sy0 = max(py0, y_min_valid)
        sy1 = min(py1, y_max_valid)
        for gx in range(grid_w):
            px0 = gx * cell_w
            px1 = min(width, px0 + cell_w)
            valid_cells += 1
            diff_sum = 0
            count = 0
            for py in range(sy0, sy1):
                row_off = py * width
                for px in range(px0, px1):
                    idx = row_off + px
                    d = curr_frame[idx] - prev_frame[idx]
                    diff_sum += -d if d < 0 else d
                    count += 1
            if count > 0 and (diff_sum / count) >= PIXEL_DIFF_THRESHOLD:
                active[gy][gx] = True
                changed_cells += 1

    ratio = (changed_cells / valid_cells) if valid_cells > 0 else 0.0
    return active, ratio


def _extract_primary_bbox(
    active: List[List[bool]],
    grid_w: int = GRID_W,
    grid_h: int = GRID_H,
) -> Optional[List[float]]:
    """对活跃网格执行 4-邻域 BFS 连通块聚类，剔除 < 1.5% 面积微弱抖动，返回最大块归一化外接框。"""
    visited = [[False] * grid_w for _ in range(grid_h)]
    total_cells = grid_w * grid_h
    min_cells = max(1, int(total_cells * MIN_CLUSTER_AREA_RATIO))

    best_count = 0
    best_box: Optional[Tuple[int, int, int, int]] = None

    for gy in range(grid_h):
        for gx in range(grid_w):
            if not active[gy][gx] or visited[gy][gx]:
                continue
            q = deque([(gx, gy)])
            visited[gy][gx] = True
            min_x = max_x = gx
            min_y = max_y = gy
            cnt = 0
            while q:
                cx, cy = q.popleft()
                cnt += 1
                if cx < min_x:
                    min_x = cx
                if cx > max_x:
                    max_x = cx
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < grid_w and 0 <= ny < grid_h and active[ny][nx] and not visited[ny][nx]:
                        visited[ny][nx] = True
                        q.append((nx, ny))
            if cnt >= min_cells and cnt > best_count:
                best_count = cnt
                best_box = (min_x, min_y, max_x, max_y)

    if best_box is None:
        return None
    x0, y0, x1, y1 = best_box
    return [
        round(x0 / grid_w, 4),
        round(y0 / grid_h, 4),
        round((x1 - x0 + 1) / grid_w, 4),
        round((y1 - y0 + 1) / grid_h, 4),
    ]


def _classify_motion_sequence(raw_ratios: Sequence[float]) -> List[str]:
    """区分静止、局部交互、连续滚动（>=3 帧持续大变化）与瞬时切页（1~2 帧突变后稳住）。"""
    n = len(raw_ratios)
    labels: List[str] = ["static"] * n
    i = 0
    while i < n:
        r = raw_ratios[i]
        if r >= LARGE_CHANGE_THRESHOLD:
            j = i
            while j < n and raw_ratios[j] >= LARGE_CHANGE_THRESHOLD:
                j += 1
            run_len = j - i
            kind = "scroll" if run_len >= SCROLL_MIN_CONSECUTIVE_FRAMES else "page_cut"
            for k in range(i, j):
                labels[k] = kind
            i = j
        elif r >= STATIC_RATIO_THRESHOLD:
            labels[i] = "local_interaction"
            i += 1
        else:
            labels[i] = "static"
            i += 1
    return labels


def _build_segments(samples: Sequence[FrameDiffSample], sample_fps: float) -> List[SegmentRecommendation]:
    if not samples:
        return []
    dt = 1.0 / max(sample_fps, 0.1)
    action_map = {
        "static": ("trim_or_fastforward", 4.0),
        "local_interaction": ("keep_focus", 1.0),
        "scroll": ("smooth_follow", 1.25),
        "page_cut": ("anchor_cut", 1.0),
    }

    segments: List[SegmentRecommendation] = []
    start_idx = 0
    while start_idx < len(samples):
        kind = samples[start_idx].motion_kind
        end_idx = start_idx
        while end_idx + 1 < len(samples) and samples[end_idx + 1].motion_kind == kind:
            end_idx += 1

        boxes = [s.diff_bbox for s in samples[start_idx : end_idx + 1] if s.diff_bbox]
        merged_bbox: Optional[List[float]] = None
        if boxes:
            x0 = min(b[0] for b in boxes)
            y0 = min(b[1] for b in boxes)
            x1 = max(b[0] + b[2] for b in boxes)
            y1 = max(b[1] + b[3] for b in boxes)
            merged_bbox = [round(x0, 4), round(y0, 4), round(x1 - x0, 4), round(y1 - y0, 4)]

        action, speed = action_map.get(kind, ("keep_focus", 1.0))
        segments.append(
            SegmentRecommendation(
                t_start=round(samples[start_idx].time_sec, 4),
                t_end=round(samples[end_idx].time_sec + dt, 4),
                motion_kind=kind,
                action=action,
                suggested_speed=speed,
                focus_bbox=merged_bbox,
            )
        )
        start_idx = end_idx + 1
    return segments


def _build_critically_damped_trajectory(
    samples: Sequence[FrameDiffSample],
    sample_fps: float,
    omega: float = 6.0,
) -> List[FocusTrajectoryPoint]:
    """二阶临界阻尼弹簧平滑聚焦轨迹（零过冲、零抖动，仅在局部交互时放大至 <= 1.8x）。"""
    dt = 1.0 / max(sample_fps, 0.1)
    cx, cy, zoom = 0.5, 0.5, 1.0
    vx, vy, vz = 0.0, 0.0, 0.0
    points: List[FocusTrajectoryPoint] = []

    for s in samples:
        if s.motion_kind == "local_interaction" and s.diff_bbox:
            bx, by, bw, bh = s.diff_bbox
            tx = min(0.85, max(0.15, bx + bw * 0.5))
            ty = min(0.85, max(0.15, by + bh * 0.5))
            span = max(bw, bh, 0.15)
            tz = min(1.8, max(1.12, 0.62 / span))
        else:
            tx, ty, tz = 0.5, 0.5, 1.0

        # 精确临界阻尼解析步进（zeta = 1.0）
        exp_term = pow(2.718281828, -omega * dt)

        def _step(cur: float, vel: float, tgt: float) -> Tuple[float, float]:
            delta = cur - tgt
            new_cur = tgt + (delta + (vel + omega * delta) * dt) * exp_term
            new_vel = (vel - omega * (vel + omega * delta) * dt) * exp_term
            return new_cur, new_vel

        cx, vx = _step(cx, vx, tx)
        cy, vy = _step(cy, vy, ty)
        zoom, vz = _step(zoom, vz, tz)
        points.append(
            FocusTrajectoryPoint(
                time_sec=round(s.time_sec, 4),
                cx=round(cx, 4),
                cy=round(cy, 4),
                zoom=round(zoom, 4),
            )
        )
    return points


def analyze_gray_frames(
    frames: Sequence[bytes],
    *,
    source_id: str,
    source_kind: str,
    width: int = 320,
    height: int = 180,
    sample_fps: float = 8.0,
) -> SequenceFrameAnalysis:
    """统一入口：对任意来源的灰度帧序列执行抗噪热区分析与轨迹生成。"""
    expected_len = width * height
    valid_frames = [f for f in frames if len(f) == expected_len]
    if len(valid_frames) < 2:
        return SequenceFrameAnalysis(
            source_id=source_id,
            source_kind=source_kind,
            sample_fps=sample_fps,
            grid_width=GRID_W,
            grid_height=GRID_H,
            duration_sec=round(len(valid_frames) / max(sample_fps, 0.1), 4),
            frame_count=len(valid_frames),
        )

    raw_ratios: List[float] = []
    raw_bboxes: List[Optional[List[float]]] = []
    for i in range(1, len(valid_frames)):
        active, ratio = _compute_grid_activity(valid_frames[i - 1], valid_frames[i], width, height)
        raw_ratios.append(ratio)
        raw_bboxes.append(_extract_primary_bbox(active) if ratio >= STATIC_RATIO_THRESHOLD else None)

    labels = _classify_motion_sequence(raw_ratios)
    samples: List[FrameDiffSample] = []
    for idx, (ratio, kind, bbox) in enumerate(zip(raw_ratios, labels, raw_bboxes), start=1):
        samples.append(
            FrameDiffSample(
                frame_index=idx,
                time_sec=round((idx - 1) / max(sample_fps, 0.1), 4),
                change_ratio=round(ratio, 4),
                motion_kind=kind,
                diff_bbox=bbox if kind == "local_interaction" else None,
            )
        )

    segments = _build_segments(samples, sample_fps)
    trajectory = _build_critically_damped_trajectory(samples, sample_fps)
    return SequenceFrameAnalysis(
        source_id=source_id,
        source_kind=source_kind,
        sample_fps=sample_fps,
        grid_width=GRID_W,
        grid_height=GRID_H,
        duration_sec=round(len(valid_frames) / max(sample_fps, 0.1), 4),
        frame_count=len(valid_frames),
        samples=samples,
        segments=segments,
        focus_trajectory=trajectory,
    )
