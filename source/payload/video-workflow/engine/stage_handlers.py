"""兼容转发壳：保留 engine.stage_handlers 旧导入路径，实际实现已拆解至 engine/pipeline/stages/。"""

from __future__ import annotations

from engine.pipeline.stages.common import (
    AUDIO_EXTS,
    IMAGE_EXTS,
    SCRIPT_EXTS,
    SUBTITLE_EXTS,
    VIDEO_EXTS,
    _get_nested,
    _load_yaml,
    _locate_tool,
    _locate_vocabulary,
    _resolve_delivery_backend,
    _run_subprocess,
    _work_dir,
    _write_json,
    _write_yaml,
)
from engine.pipeline.stages.registry import build_default_handlers
from engine.pipeline.stages.s00_preflight import handle_stage0_preflight
from engine.pipeline.stages.s01_media_audit import (
    _load_media_manifest_map,
    _try_vision_describe_asset,
    detect_media_aspect_recommendation,
    handle_stage1_media_audit,
    probe_visual_dimensions,
)
from engine.pipeline.stages.s02_5_tts_align import handle_stage2_5_tts_align
from engine.pipeline.stages.s02_blueprint import handle_stage2_blueprint
from engine.pipeline.stages.s03_capability import handle_stage3_capability_resolution
from engine.pipeline.stages.s04_5_motion_graphics import handle_stage4_5_motion_graphics
from engine.pipeline.stages.s04_execution_plan import handle_stage4_execution_plan
from engine.pipeline.stages.s05_assembly import handle_stage5_assembly
from engine.pipeline.stages.s06_finishing import handle_stage6_finishing
from engine.pipeline.stages.s07_prerender_qa import handle_stage7_prerender_qa
from engine.pipeline.stages.s08_render import handle_stage8_render
from engine.pipeline.stages.s09_post_render_qa import handle_stage9_post_render_qa
from engine.pipeline.stages.s10_closeout import handle_stage10_closeout

__all__ = [
    "AUDIO_EXTS",
    "IMAGE_EXTS",
    "SCRIPT_EXTS",
    "SUBTITLE_EXTS",
    "VIDEO_EXTS",
    "build_default_handlers",
    "detect_media_aspect_recommendation",
    "handle_stage0_preflight",
    "handle_stage1_media_audit",
    "handle_stage2_blueprint",
    "handle_stage2_5_tts_align",
    "handle_stage3_capability_resolution",
    "handle_stage4_execution_plan",
    "handle_stage4_5_motion_graphics",
    "handle_stage5_assembly",
    "handle_stage6_finishing",
    "handle_stage7_prerender_qa",
    "handle_stage8_render",
    "handle_stage9_post_render_qa",
    "handle_stage10_closeout",
    "probe_visual_dimensions",
]
