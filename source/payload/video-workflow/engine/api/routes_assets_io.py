"""资产库全品类统一导入/导出 API 路由服务。"""

from __future__ import annotations

from typing import Any, Dict

from engine.api.app import StudioAppContext
from engine.skills.asset_packager import export_asset_package, import_asset_package


def handle_export_asset(ctx: StudioAppContext, asset_type: str, asset_id: str) -> Dict[str, Any]:
    """统一导出任意类型资产包（.cfasset.json / .cfasset.zip）。"""
    return export_asset_package(
        ctx.workflow_root,
        asset_type=asset_type,
        asset_id=asset_id,
        workspace_root=ctx.active_workspace,
    )


def handle_import_asset(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """统一导入任意类型资产包并广播刷新事件。"""
    filename = str(payload.get("filename") or "").strip()
    content_base64 = str(payload.get("content_base64") or "").strip()
    if not content_base64:
        raise ValueError("缺少资产包文件内容 (content_base64)")
    result = import_asset_package(
        ctx.workflow_root,
        filename=filename or "asset.cfasset.json",
        content_base64=content_base64,
        asset_type_hint=str(payload.get("asset_type_hint") or "").strip(),
    )
    ctx.event_bus.publish("skills_updated", {"asset_imported": result.get("asset_id"), "asset_type": result.get("asset_type")})
    return result
