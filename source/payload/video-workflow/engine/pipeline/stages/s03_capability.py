"""Stage 3: Capability Resolution 逻辑能力解析。"""

from __future__ import annotations

from typing import Any, Dict, List
import json

from engine.pipeline.stages.common import (
    _get_nested,
    _load_yaml,
    _locate_vocabulary,
    _resolve_delivery_backend,
    _work_dir,
    _write_yaml,
)
from engine.renderers.ffmpeg.binaries import ensure_ffmpeg_tools
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.storage.run_store import load_effective_blueprint
from engine.style_registry import resolve_style


def handle_stage3_capability_resolution(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """根据 L2 capability-policy.yaml 与 L1 词表，确定性产出 capability-resolution.yaml。"""
    brief = _load_yaml(ctx.brief_path)
    style_id = str(_get_nested(brief, "editing.skill"))
    style_desc = resolve_style(
        style_id=style_id,
        workspace_root=ctx.workspace_root,
        workflow_root=ctx.workflow_root,
    )
    vocab_doc = _load_yaml(_locate_vocabulary(ctx))
    vocab_map = vocab_doc.get("vocabulary") or {}
    policy_doc = style_desc.capability_policy

    resolution: Dict[str, Any] = {}
    coverage = {
        "unit": "logical_capability_id",
        "required_total": 0,
        "required_verified": 0,
        "required_unresolved": 0,
        "preferred_total": 0,
        "preferred_verified": 0,
        "preferred_fallback_capable": 0,
        "preferred_unresolved": 0,
        "optional_total": 0,
        "optional_verified": 0,
    }
    degradation_occurred = False
    blocked_ids: List[str] = []

    for section_key, section_val in policy_doc.items():
        if section_key in ("schema_version", "style_id") or not isinstance(section_val, dict):
            continue
        for _group_key, group_val in section_val.items():
            if not isinstance(group_val, dict):
                continue
            fallbacks = group_val.get("fallback") or {}
            for req_level in ("required", "preferred", "optional"):
                cap_ids = group_val.get(req_level) or []
                for cap_id in cap_ids:
                    if cap_id in resolution:
                        continue
                    l1_entry = vocab_map.get(cap_id) or {}
                    l1_status = str(l1_entry.get("status", "UNKNOWN"))

                    if req_level == "required":
                        coverage["required_total"] += 1
                    elif req_level == "preferred":
                        coverage["preferred_total"] += 1
                    else:
                        coverage["optional_total"] += 1

                    if l1_status == "VERIFIED":
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "SELECTED",
                            "selected_capability": cap_id,
                            "fallback_used": False,
                        }
                        if req_level == "required":
                            coverage["required_verified"] += 1
                        elif req_level == "preferred":
                            coverage["preferred_verified"] += 1
                        else:
                            coverage["optional_verified"] += 1
                        continue

                    # 尝试 L2 定义的 fallback 链
                    fb_candidates = fallbacks.get(cap_id) or []
                    chosen_fb = None
                    for fb in fb_candidates:
                        target_id = fb.get("target") if isinstance(fb, dict) else None
                        if target_id and str((vocab_map.get(target_id) or {}).get("status")) == "VERIFIED":
                            chosen_fb = fb
                            break

                    if chosen_fb is not None:
                        degradation_occurred = True
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "FALLBACK",
                            "selected_capability": chosen_fb["target"],
                            "fallback_used": True,
                            "effect_preservation": chosen_fb.get("effect_preservation", "partial"),
                            "degradation_level": chosen_fb.get("degradation_level", "medium"),
                            "style_impact": chosen_fb.get("style_impact", ""),
                            "reason": chosen_fb.get("reason", ""),
                        }
                        if req_level == "preferred":
                            coverage["preferred_fallback_capable"] += 1
                    elif req_level == "optional":
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "OMITTED",
                            "selected_capability": None,
                            "fallback_used": False,
                        }
                    elif req_level == "preferred":
                        coverage["preferred_unresolved"] += 1
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "OMITTED",
                            "selected_capability": None,
                            "fallback_used": False,
                            "reason": "PREFERRED 能力未 VERIFIED 且无可用 fallback",
                        }
                    else:
                        coverage["required_unresolved"] += 1
                        blocked_ids.append(cap_id)
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "BLOCKED",
                            "selected_capability": None,
                            "fallback_used": False,
                        }

    backend = _resolve_delivery_backend(brief)
    res_path = _write_yaml(
        _work_dir(ctx) / "capability-resolution.yaml",
        {
            "schema_version": 1,
            "production_id": _get_nested(brief, "production.id"),
            "style_id": style_id,
            "execution_backend": backend,
            "requires_davinci_resolve": backend != "ffmpeg",
            "resolution": resolution,
            "degradation": {
                "occurred": degradation_occurred,
                "acceptable": len(blocked_ids) == 0,
                "style_impact": "degraded_via_policy_fallback" if degradation_occurred else "none",
            },
            "coverage": coverage,
        },
    )

    if blocked_ids:
        raise RuntimeError(f"CAPABILITY_RESOLUTION_BLOCKED: 缺少必需能力: {', '.join(blocked_ids)}")

    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"能力解析完成 (backend={backend}): required={coverage['required_verified']}/{coverage['required_total']}, "
            f"preferred_verified={coverage['preferred_verified']}, fallback={coverage['preferred_fallback_capable']}"
        ),
        artifacts=[str(res_path)],
        details={"coverage": coverage, "execution_backend": backend},
    )
