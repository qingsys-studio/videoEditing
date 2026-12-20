"""Stage 处理器注册表。"""

from __future__ import annotations

from typing import Dict

from engine.pipeline.stages.s00_preflight import handle_stage0_preflight
from engine.pipeline.stages.s01_media_audit import handle_stage1_media_audit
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
from engine.state_machine import StageHandler


def build_default_handlers() -> Dict[str, StageHandler]:
    """构建标准 13 阶段默认处理器映射表。"""
    return {
        "stage0_preflight": handle_stage0_preflight,
        "stage1_media_audit": handle_stage1_media_audit,
        "stage2_blueprint": handle_stage2_blueprint,
        "stage2_5_tts_align": handle_stage2_5_tts_align,
        "stage3_capability_resolution": handle_stage3_capability_resolution,
        "stage4_execution_plan": handle_stage4_execution_plan,
        "stage4_5_motion_graphics": handle_stage4_5_motion_graphics,
        "stage5_assembly": handle_stage5_assembly,
        "stage6_finishing": handle_stage6_finishing,
        "stage7_prerender_qa": handle_stage7_prerender_qa,
        "stage8_render": handle_stage8_render,
        "stage9_post_render_qa": handle_stage9_post_render_qa,
        "stage10_closeout": handle_stage10_closeout,
    }
