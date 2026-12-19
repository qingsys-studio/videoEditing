"""Stage 4.5: Motion Graphics 预编译 DSL 渲染与占位降级 Fail-Closed 门禁。"""

from __future__ import annotations

from typing import Any, Dict

from engine.contracts.world_spec import legacy_blueprint_to_world_spec, validate_world_spec
from engine.pipeline.stages.common import _get_nested, _load_yaml, _resolve_delivery_backend, _work_dir
from engine.renderers.motion_studio_dsl import run_motion_graphics_pass
from engine.renderers.registry import build_default_registry
from engine.state_machine import STAGE_COMPLETED, STAGE_SKIPPED, PipelineContext, StageResult
from engine.storage.atomic_io import atomic_write_json
from engine.storage.run_store import load_effective_blueprint


def handle_stage4_5_motion_graphics(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """扫描 motion_graphic 镜头，执行预编译 DSL 渲染、SHA256 缓存与占位降级门禁。"""
    brief = _load_yaml(ctx.brief_path)
    work_dir = _work_dir(ctx)
    bp = load_effective_blueprint(work_dir) or {}
    mg_shots = [
        shot
        for shot in (_get_nested(bp, "assembly_plan.shots") or [])
        if isinstance(shot, dict) and shot.get("shot_kind") == "motion_graphic"
    ]

    backend = _resolve_delivery_backend(brief)
    graphics_enabled = bool(_get_nested(brief, "features.graphics"))
    if not mg_shots or (not graphics_enabled and backend != "ffmpeg"):
        return StageResult(
            status=STAGE_SKIPPED,
            summary="无程序化动画镜头或未启用 features.graphics，默认跳过",
            artifacts=[],
            details={"graphics_enabled": graphics_enabled, "motion_graphic_shots": len(mg_shots)},
        )

    # WP3 主干收口：始终先产出并冻结经 Schema 校验的 WorldSpec v2.1（world-spec.json），并探测默认 WebView2Renderer
    world_spec_path = work_dir / "world-spec.json"
    all_shots = _get_nested(bp, "assembly_plan.shots") or []
    world_spec = legacy_blueprint_to_world_spec({"shots": all_shots} if all_shots else bp)
    ws_ok, _ws_errs = validate_world_spec(world_spec)
    if ws_ok:
        atomic_write_json(world_spec_path, world_spec.to_dict())

    registry = build_default_registry(
        workspace_root=ctx.workspace_root,
        workflow_root=ctx.workflow_root,
        studio_config=ctx.options.get("motion_studio_config"),
    )
    preferred_renderer = registry.resolve_preferred()
    preferred_renderer_id = preferred_renderer.renderer_id if preferred_renderer else "none"

    mg_res = run_motion_graphics_pass(
        workspace_root=ctx.workspace_root,
        workflow_root=ctx.workflow_root,
        brief=brief,
        blueprint=bp,
        dry_run=ctx.dry_run,
        studio_config=ctx.options.get("motion_studio_config"),
        progress_callback=ctx.options.get("progress_callback"),
        cancel_event=ctx.options.get("cancel_event"),
        register_process=ctx.options.get("register_process"),
    )

    degraded_shots = [
        {"shot_id": rec.shot_id, "reason": rec.degrade_reason}
        for rec in mg_res.records
        if rec.mode == "degraded_placeholder"
    ]
    strict_gate = bool(ctx.options.get("strict_motion_gate", False)) or bool(mg_res.external_cli_used)
    allow_degraded = bool(ctx.options.get("allow_degraded_fallback", False))
    if not ctx.dry_run and mg_res.degraded_count > 0 and strict_gate and not allow_degraded:
        summary_lines = "; ".join(f"{d['shot_id']}({d['reason'][:100]})" for d in degraded_shots)
        raise RuntimeError(
            f"Stage 4.5 质量门禁阻断：检测到 {mg_res.degraded_count} 个镜头退化为占位视频 [{summary_lines}]。"
            "严禁静默合成劣质占位视频；请修复后重跑，或显式开启 allow_degraded_fallback 放行。"
        )

    artifacts = [str(mg_res.manifest_path)]
    if world_spec_path.is_file():
        artifacts.append(str(world_spec_path))
    if mg_res.sfx_cues_path and mg_res.sfx_cues_path.is_file():
        artifacts.append(str(mg_res.sfx_cues_path))
    if not ctx.dry_run:
        for rec in mg_res.records:
            if rec.clip_path.is_file():
                artifacts.append(str(rec.clip_path))

    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"程序化动画调度完成（shots={len(mg_res.records)}, rendered={mg_res.rendered_count}, "
            f"cache_hits={mg_res.cache_hits}, degraded={mg_res.degraded_count}, "
            f"external_cli={mg_res.external_cli_used}, sfx={mg_res.total_sfx_cues}）"
        ),
        artifacts=artifacts,
        details={
            "motion_graphic_shots": len(mg_res.records),
            "rendered_count": mg_res.rendered_count,
            "cache_hits": mg_res.cache_hits,
            "degraded_count": mg_res.degraded_count,
            "degraded_shots": degraded_shots,
            "external_cli_used": mg_res.external_cli_used,
            "preferred_renderer": preferred_renderer_id,
            "world_spec_path": str(world_spec_path) if world_spec_path.is_file() else "",
            "total_sfx_cues": mg_res.total_sfx_cues,
        },
    )
