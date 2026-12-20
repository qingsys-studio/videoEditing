"""3D 灵感与模型仓库 HTTP API 路由处理器（严格 <= 100 行）。"""

from __future__ import annotations

import base64
from typing import Any, Dict

from engine.api.app import StudioAppContext
from engine.skills.three_vault import delete_vault_item, import_vault_asset, list_vault_items


def handle_list_three_vault(ctx: StudioAppContext) -> Dict[str, Any]:
    return {"items": list_vault_items(ctx.workflow_root)}


def handle_import_three_vault(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    filename = str(payload.get("filename") or "").strip()
    b64 = str(payload.get("content_base64") or "").strip()
    if not filename or not b64:
        raise ValueError("必须提供 filename 与 content_base64")
    raw = base64.b64decode(b64)
    item = import_vault_asset(
        ctx.workflow_root,
        filename=filename,
        raw_bytes=raw,
        title=str(payload.get("title") or "").strip(),
        notes=str(payload.get("notes") or "").strip(),
    )
    return {"ok": True, "item": item, "items": list_vault_items(ctx.workflow_root)}


def handle_delete_three_vault(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    item_id = str(payload.get("item_id") or "").strip()
    deleted = delete_vault_item(ctx.workflow_root, item_id)
    if not deleted:
        raise ValueError("无法删除该条目（仅支持删除用户自行导入的 3D 仓库条目）")
    return {"ok": True, "deleted": item_id, "items": list_vault_items(ctx.workflow_root)}
