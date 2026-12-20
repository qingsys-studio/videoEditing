"""Stage 4: Execution Plan 生成执行计划。"""

from __future__ import annotations

from typing import Any, Dict, List
import sys

from engine.pipeline.stages.common import (
    _get_nested,
    _load_yaml,
    _locate_tool,
    _resolve_delivery_backend,
    _run_subprocess,
    _work_dir,
    _write_json,
    _write_yaml,
)
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.storage.run_store import load_effective_blueprint


def handle_stage4_execution_plan(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """汇总 Brief、Blueprint 与 Capability Resolution 生成执行计划，并在适用时编译终片渲染契约。"""
    brief = _load_yaml(ctx.brief_path)
    work_dir = _work_dir(ctx)
    blueprint = load_effective_blueprint(work_dir) or {}
    cap_res_path = (work_dir / "capability-resolution.yaml") if (work_dir / "capability-resolution.yaml").is_file() else (ctx.production_dir / "capability-resolution.yaml")
    cap_res = _load_yaml(cap_res_path) if cap_res_path.is_file() else {}

    backend = _resolve_delivery_backend(brief)
    artifacts: List[str] = []
    contract_tool = _locate_tool(ctx, "build-final-render-contract-from-brief.py")
    contract_path = ctx.production_dir / "final-render-contract.json"
    contract_built = False

    if (
        backend != "ffmpeg"
        and not ctx.dry_run
        and contract_tool is not None
        and _get_nested(brief, "delivery.ready") is True
        and (
            _get_nested(brief, "delivery.subtitle_renderer_route")
            or not _get_nested(brief, "features.subtitles")
        )
    ):
        _run_subprocess(
            [
                sys.executable,
                str(contract_tool),
                "--brief",
                str(ctx.brief_path),
                "--workspace-root",
                str(ctx.workspace_root),
                "--out",
                str(contract_path),
            ],
            cwd=ctx.workspace_root,
        )
        if contract_path.is_file():
            artifacts.append(str(contract_path))
            contract_built = True

    shots = (_get_nested(blueprint, "assembly_plan.shots") or [])
    plan_path = _write_json(
        ctx.production_dir / "execution-plan.json",
        {
            "generated_at": utc_now_iso(),
            "production_id": _get_nested(brief, "production.id"),
            "style_id": _get_nested(brief, "editing.skill"),
            "execution_backend": backend,
            "format": brief.get("format", {}),
            "output": brief.get("output", {}),
            "shot_count": len(shots),
            "degradation": cap_res.get("degradation", {}),
            "final_render_contract_built": contract_built,
            "dry_run": ctx.dry_run,
        },
    )
    artifacts.insert(0, str(plan_path))
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"执行计划已生成（backend={backend}, shots={len(shots)}, contract_built={contract_built}）",
        artifacts=artifacts,
        details={"execution_backend": backend, "shot_count": len(shots), "contract_built": contract_built},
    )
