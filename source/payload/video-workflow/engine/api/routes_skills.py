"""FX 场景特效风格库与 L2 叙事剪辑风格薄路由封装。"""

from __future__ import annotations

from typing import Any, Dict

from engine.api.app import StudioAppContext
from engine.contracts.paradigm_registry import list_visual_paradigms
from engine.skills.fx_registry import (
    export_fx_style,
    import_fx_style,
    list_fx_cards,
    save_custom_fx_style,
)
from engine.skills.narrative_registry import (
    export_narrative_style_zip,
    import_narrative_style_zip,
    list_narrative_cards,
    list_narrative_style_files,
    save_narrative_style_file,
)


def list_all_skills(ctx: StudioAppContext) -> Dict[str, Any]:
    return {
        "narrative_styles": list_narrative_cards(ctx.workflow_root, workspace_root=ctx.active_workspace),
        "fx_styles": list_fx_cards(ctx.workflow_root),
        "visual_paradigms": list_visual_paradigms(),
    }


def handle_save_fx(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    res = save_custom_fx_style(ctx.workflow_root, payload)
    ctx.event_bus.publish("skills_updated", {"fx_style_id": res["fx_style"]["id"]})
    return res


def handle_export_fx(ctx: StudioAppContext, style_id: str) -> Dict[str, Any]:
    return export_fx_style(ctx.workflow_root, style_id)


def handle_import_fx(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    res = import_fx_style(ctx.workflow_root, payload)
    ctx.event_bus.publish("skills_updated", {"fx_style_id": res["fx_style"]["id"]})
    return res


def handle_list_narrative_files(ctx: StudioAppContext, style_id: str) -> Dict[str, Any]:
    return list_narrative_style_files(ctx.workflow_root, style_id, workspace_root=ctx.active_workspace)


def handle_save_narrative_file(ctx: StudioAppContext, style_id: str, rel_path: str, content: str) -> Dict[str, Any]:
    res = save_narrative_style_file(
        ctx.workflow_root,
        style_id,
        rel_path=rel_path,
        content=content,
        workspace_root=ctx.active_workspace,
    )
    ctx.event_bus.publish("skills_updated", {"narrative_style_id": style_id})
    return res


def handle_export_narrative(ctx: StudioAppContext, style_id: str) -> Dict[str, Any]:
    return export_narrative_style_zip(ctx.workflow_root, style_id, workspace_root=ctx.active_workspace)


def handle_import_narrative(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    res = import_narrative_style_zip(ctx.workflow_root, payload)
    ctx.event_bus.publish("skills_updated", {"narrative_style_id": res["style_id"]})
    return res
