"""L4 API 路由：Vault 产品库、Campaign 多企划切换与旧工作区无损迁移接口。"""

from __future__ import annotations

from typing import Any, Dict

from engine.api.app import StudioAppContext
from engine.storage.campaign_store import (
    create_campaign,
    ensure_default_campaign,
    list_campaigns,
    set_active_campaign,
)
from engine.storage.vault_migrator import detect_workspace_layout, migrate_legacy_workspace
from engine.storage.vault_store import index_vault_media, init_or_load_vault, load_asset_index


def get_vault_overview(ctx: StudioAppContext) -> Dict[str, Any]:
    """返回当前打开目录的 Vault 布局、企划列表、连拍分组与共享索引统计。"""
    ws = ctx.active_workspace
    if ws is None:
        return {
            "opened": False,
            "layout": "empty",
            "vault_meta": None,
            "campaigns": [],
            "active_campaign": None,
            "sequence_groups": [],
            "indexed_assets": 0,
        }
    layout = detect_workspace_layout(ws)
    if layout == "legacy_v1":
        return {
            "opened": True,
            "layout": "legacy_v1",
            "vault_meta": None,
            "campaigns": [],
            "active_campaign": None,
            "sequence_groups": [],
            "indexed_assets": 0,
        }
    meta = init_or_load_vault(ws)
    active_camp = ensure_default_campaign(ws)
    idx = load_asset_index(ws)
    active_assets = [
        v for v in (idx.get("assets") or {}).values() if isinstance(v, dict) and not v.get("soft_deleted")
    ]
    return {
        "opened": True,
        "layout": "vault_v2",
        "vault_meta": meta.to_dict(),
        "campaigns": list_campaigns(ws),
        "active_campaign": active_camp.to_dict(),
        "sequence_groups": list(idx.get("sequence_groups") or []),
        "indexed_assets": len(active_assets),
    }


def handle_create_campaign(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("请先新建或打开一个产品项目")
    if detect_workspace_layout(ws) == "legacy_v1":
        migrate_legacy_workspace(ws)
    cfg = create_campaign(
        ws,
        name=str(payload.get("name") or "新宣发企划"),
        aspect=str(payload.get("aspect") or "auto"),
        style_id=str(payload.get("style_id") or "cinema-director-vibe"),
        fx_styles=payload.get("fx_styles") if isinstance(payload.get("fx_styles"), list) else None,
        content_locale=str(payload.get("content_locale") or "auto"),
        track_mode=str(payload.get("track_mode") or "world_multicam"),
        set_active=True,
    )
    ctx.event_bus.publish("workspace_updated", {"campaign_id": cfg.campaign_id})
    return {"ok": True, "campaign": cfg.to_dict(), "vault": get_vault_overview(ctx)}


def handle_switch_campaign(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("当前未打开项目")
    cid = str(payload.get("campaign_id") or "").strip()
    if not cid:
        raise ValueError("缺少 campaign_id")
    cfg = set_active_campaign(ws, cid)
    ctx.event_bus.publish("workspace_updated", {"campaign_id": cfg.campaign_id})
    return {"ok": True, "campaign": cfg.to_dict(), "vault": get_vault_overview(ctx)}


def handle_migrate_vault(ctx: StudioAppContext) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("当前未打开项目")
    res = migrate_legacy_workspace(ws)
    index_vault_media(ws, cache_objects=True)
    ctx.event_bus.publish("workspace_updated", {"migrated": True})
    return {"ok": True, "migration": res, "vault": get_vault_overview(ctx)}
