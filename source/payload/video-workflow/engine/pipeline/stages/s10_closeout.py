"""Stage 10: Closeout 汇总收尾。"""

from __future__ import annotations

from typing import Any, Dict

from engine.pipeline.stages.common import _get_nested, _load_yaml, _write_json
from engine.state_machine import PIPELINE_STAGES, STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso


def handle_stage10_closeout(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """汇总全部阶段结果与产物快照，生成最终 closeout-report.json。"""
    brief = _load_yaml(ctx.brief_path)
    stage_statuses = {
        name: state["stages"][name]["status"] for name in PIPELINE_STAGES if name != "stage10_closeout"
    }
    closeout_path = _write_json(
        ctx.production_dir / "closeout-report.json",
        {
            "closed_at": utc_now_iso(),
            "production_id": _get_nested(brief, "production.id"),
            "style_id": _get_nested(brief, "editing.skill"),
            "dry_run": ctx.dry_run,
            "final_state": "DRY_RUN_COMPLETED" if ctx.dry_run else "READY_FOR_OWNER_REVIEW",
            "stage_statuses": stage_statuses,
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary="Closeout 收尾完成",
        artifacts=[str(closeout_path)],
        details={"final_state": "DRY_RUN_COMPLETED" if ctx.dry_run else "READY_FOR_OWNER_REVIEW"},
    )
