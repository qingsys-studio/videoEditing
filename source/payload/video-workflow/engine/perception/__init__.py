"""L2 统一视觉感知与连续状态序列热区分析插件层。"""

from engine.perception.frame_diff_core import analyze_gray_frames
from engine.perception.sequence_analyzer import (
    DEFAULT_GRAY_HEIGHT,
    DEFAULT_GRAY_WIDTH,
    DEFAULT_SAMPLE_FPS,
    analyze_png_sequence_with_cache,
    analyze_video_with_cache,
    compute_sequence_cache_key,
    extract_gray_frames_from_images,
    extract_gray_frames_from_video,
    load_perception_cache,
    save_perception_cache,
)

__all__ = [
    "DEFAULT_GRAY_HEIGHT",
    "DEFAULT_GRAY_WIDTH",
    "DEFAULT_SAMPLE_FPS",
    "analyze_gray_frames",
    "analyze_png_sequence_with_cache",
    "analyze_video_with_cache",
    "compute_sequence_cache_key",
    "extract_gray_frames_from_images",
    "extract_gray_frames_from_video",
    "load_perception_cache",
    "save_perception_cache",
]
