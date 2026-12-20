"""L0 纯契约：连续状态视觉感知与序列热区分析模型（零外部依赖）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


PERCEPTION_SCHEMA_VERSION = "1.0"

VALID_MOTION_KINDS = (
    "static",
    "local_interaction",
    "scroll",
    "page_cut",
)

VALID_SEGMENT_ACTIONS = (
    "trim_or_fastforward",
    "keep_focus",
    "smooth_follow",
    "anchor_cut",
)


@dataclass
class FrameDiffSample:
    """相邻帧变化采样点（对应 8–10fps 灰度流或连拍序列帧间差分）。"""

    frame_index: int
    time_sec: float
    change_ratio: float
    motion_kind: str  # static | local_interaction | scroll | page_cut
    diff_bbox: Optional[List[float]] = None  # 归一化 [x, y, w, h]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SegmentRecommendation:
    """基于变化曲线自动切分的剪辑/变速/运镜推荐段。"""

    t_start: float
    t_end: float
    motion_kind: str
    action: str  # trim_or_fastforward | keep_focus | smooth_follow | anchor_cut
    suggested_speed: float = 1.0
    focus_bbox: Optional[List[float]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FocusTrajectoryPoint:
    """临界阻尼平滑后的虚拟摄影机聚焦轨迹点。"""

    time_sec: float
    cx: float
    cy: float
    zoom: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SequenceFrameAnalysis:
    """连拍 PNG 序列或 .mp4 实操录屏的完整视觉感知结果（外置 cache/perception/<sha256>.json）。"""

    source_id: str
    source_kind: str  # png_sequence | video_clip
    sample_fps: float
    grid_width: int
    grid_height: int
    duration_sec: float
    frame_count: int
    samples: List[FrameDiffSample] = field(default_factory=list)
    segments: List[SegmentRecommendation] = field(default_factory=list)
    focus_trajectory: List[FocusTrajectoryPoint] = field(default_factory=list)
    schema_version: str = PERCEPTION_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_compact_summary(self) -> Dict[str, Any]:
        """写入 asset-index.json 的轻量摘要（避免大体积逐帧曲线污染主索引）。"""
        counts: Dict[str, int] = {k: 0 for k in VALID_MOTION_KINDS}
        for s in self.samples:
            counts[s.motion_kind] = counts.get(s.motion_kind, 0) + 1
        return {
            "source_id": self.source_id,
            "source_kind": self.source_kind,
            "sample_fps": self.sample_fps,
            "duration_sec": round(self.duration_sec, 3),
            "frame_count": self.frame_count,
            "segment_count": len(self.segments),
            "motion_counts": counts,
        }
