"""可插拔渲染器层导出（严禁反向导入 api / agent 层）。"""

from engine.renderers.experimental_tsx_renderer import (
    ALLOWED_TSX_PACKAGES,
    is_experimental_tsx_enabled,
    lint_custom_shot_tsx,
    try_generate_experimental_tsx,
)
from engine.renderers.motion_studio_dsl import (
    MotionGraphicsPassResult,
    MotionGraphicsRunnerError,
    MotionShotRenderRecord,
    MotionStudioDSLRenderer,
    compute_motion_cache_key,
    run_motion_graphics_pass,
)
from engine.renderers.registry import (
    MotionStudioConfig,
    RendererRegistry,
    build_default_registry,
    load_motion_studio_config,
)

__all__ = [
    "ALLOWED_TSX_PACKAGES",
    "MotionGraphicsPassResult",
    "MotionGraphicsRunnerError",
    "MotionShotRenderRecord",
    "MotionStudioConfig",
    "MotionStudioDSLRenderer",
    "RendererRegistry",
    "build_default_registry",
    "compute_motion_cache_key",
    "is_experimental_tsx_enabled",
    "lint_custom_shot_tsx",
    "load_motion_studio_config",
    "run_motion_graphics_pass",
    "try_generate_experimental_tsx",
]
