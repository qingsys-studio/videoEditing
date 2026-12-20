"""Stage 2: Edit Blueprint 定点 LLM 分镜规划与强校验。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
import json
import shutil

from engine.blueprint_planner import generate_edit_blueprint, validate_edit_blueprint
from engine.pipeline.stages.common import _get_nested, _load_yaml, _work_dir
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.storage.run_store import save_approved_blueprint
from engine.style_registry import resolve_style


def handle_stage2_blueprint(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """dry-run 模式下快速生成/复用占位蓝图；正常模式下调用 blueprint_planner 生成并校验蓝图。"""
    brief = _load_yaml(ctx.brief_path)
    work_dir = _work_dir(ctx)
    blueprint_path = (work_dir / "blueprint.yaml") if (work_dir / "blueprint.yaml").is_file() else (work_dir / "edit-blueprint.yaml")
    regenerate = bool(ctx.options.get("regenerate_blueprint", False))

    if blueprint_path.is_file() and regenerate:
        try:
            shutil.copy2(blueprint_path, work_dir / "edit-blueprint.prev.yaml")
        except OSError:
            pass

    if blueprint_path.is_file() and not regenerate:
        bp = _load_yaml(blueprint_path)
        beats = bp.get("beats") or []
        shots = (_get_nested(bp, "assembly_plan.shots") or [])
        if not ctx.dry_run:
            audit_file = work_dir / "media-audit.json"
            if audit_file.is_file():
                media_audit = json.loads(audit_file.read_text(encoding="utf-8"))
                val_errors = validate_edit_blueprint(bp, brief=brief, media_audit=media_audit)
                if val_errors:
                    raise ValueError(
                        "工作区已有 edit-blueprint.yaml 未通过强校验: " + "; ".join(val_errors)
                    )
        return StageResult(
            status=STAGE_COMPLETED,
            summary=f"复用工作区已有 {blueprint_path.name}（beats={len(beats)}, shots={len(shots)}）",
            artifacts=[str(blueprint_path)],
            details={
                "mode": "existing_blueprint",
                "beat_count": len(beats),
                "shot_count": len(shots),
            },
        )

    if not ctx.dry_run:
        plan_res = generate_edit_blueprint(
            workspace_root=ctx.workspace_root,
            workflow_root=ctx.workflow_root,
            llm_client=ctx.options.get("llm_client"),
            mock_response_provider=ctx.options.get("mock_response_provider"),
            max_retries=ctx.options.get("max_retries"),
        )
        beats = plan_res.blueprint.get("beats") or []
        shots = (_get_nested(plan_res.blueprint, "assembly_plan.shots") or [])
        return StageResult(
            status=STAGE_COMPLETED,
            summary=(
                f"LLM 分镜蓝图生成成功（model={plan_res.model}, retries={plan_res.retries}, "
                f"beats={len(beats)}, shots={len(shots)}）"
            ),
            artifacts=[str(plan_res.blueprint_path)],
            details={
                "mode": "llm_planner",
                "model": plan_res.model,
                "attempts": plan_res.attempts,
                "retries": plan_res.retries,
                "used_mock": plan_res.used_mock,
                "beat_count": len(beats),
                "shot_count": len(shots),
            },
        )

    audit_file = work_dir / "media-audit.json"
    audit_data = (
        json.loads(audit_file.read_text(encoding="utf-8"))
        if audit_file.is_file()
        else {"assets": {"video": []}}
    )
    video_assets = (audit_data.get("assets") or {}).get("video") or []
    first_video = video_assets[0]["filename"] if video_assets else "placeholder-clip.mp4"

    placeholder_bp: Dict[str, Any] = {
        "version": 1,
        "production_id": _get_nested(brief, "production.id"),
        "style": {"skill": _get_nested(brief, "editing.skill")},
        "author_intent": {
            "global": _get_nested(brief, "content.author_intent.global"),
            "local": _get_nested(brief, "content.author_intent.local") or [],
        },
        "review_before_edit": bool(_get_nested(brief, "production_options.review_before_edit")),
        "planner_mode": "dry_run_placeholder",
        "beats": [
            {
                "beat_id": "B01",
                "narrative_function": "ESTABLISH",
                "source_content_range": "0.0-4.0",
                "visual_intent": "Dry-run placeholder establish shot",
                "pacing": "medium",
                "sound_music_intent": "narration dominant",
                "subtitle_graphics_intent": "standard caption",
                "capability_requirements": {
                    "required": ["visual.select_asset", "visual.reframe.static", "edit.cut"],
                    "preferred": ["visual.motion.push_in"],
                    "optional": [],
                },
            }
        ],
        "capability_requirements": {},
        "assembly_plan": {
            "shots": [
                {
                    "shot_id": "B01-S01",
                    "beat_id": "B01",
                    "shot_kind": "footage",
                    "source_asset": first_video,
                    "source_range": {"in_sec": 0.0, "out_sec": 4.0},
                    "timeline_duration_sec": 4.0,
                    "reframe": {"required": True, "applied": False, "scale": None, "position": {"x": 0, "y": 0}},
                    "pacing_exempt": False,
                    "editorial_reason": None,
                }
            ]
        },
        "notes": "Generated by standalone engine dry-run placeholder.",
    }
    saved_bp = save_approved_blueprint(work_dir, placeholder_bp)
    return StageResult(
        status=STAGE_COMPLETED,
        summary="Dry-run 生成占位 blueprint.yaml（跳过 LLM 调用）",
        artifacts=[str(saved_bp)],
        details={"mode": "dry_run_placeholder", "beat_count": 1, "shot_count": 1},
    )
