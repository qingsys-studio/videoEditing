"""兼容转发壳：保留 engine.motion_graphics_runner 旧导入路径，实际实现已迁至 engine/renderers/。"""

from __future__ import annotations

from engine.pipeline.process_supervisor import strip_ansi
from engine.renderers.experimental_tsx_renderer import (
    ALLOWED_TSX_PACKAGES,
    is_experimental_tsx_enabled,
    lint_custom_shot_tsx,
    try_generate_experimental_tsx as _try_generate_custom_shot_scene,
)
from engine.renderers.motion_studio_dsl import (
    MotionGraphicsPassResult,
    MotionGraphicsRunnerError,
    MotionShotRenderRecord,
    MotionStudioDSLRenderer,
    _compute_shot_timeline_starts,
    _render_high_contrast_fallback_clip,
    _run_subprocess,
    compute_motion_cache_key,
    run_motion_graphics_pass,
)
from engine.renderers.registry import (
    MotionStudioConfig,
    load_motion_studio_config,
)

__all__ = [
    "ALLOWED_TSX_PACKAGES",
    "MotionGraphicsPassResult",
    "MotionGraphicsRunnerError",
    "MotionShotRenderRecord",
    "MotionStudioConfig",
    "MotionStudioDSLRenderer",
    "_compute_shot_timeline_starts",
    "_render_high_contrast_fallback_clip",
    "_run_subprocess",
    "_try_generate_custom_shot_scene",
    "compute_motion_cache_key",
    "is_experimental_tsx_enabled",
    "lint_custom_shot_tsx",
    "load_motion_studio_config",
    "run_motion_graphics_pass",
    "strip_ansi",
]
