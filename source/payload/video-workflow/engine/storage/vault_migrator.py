"""L1 存储层：旧版单层工作区（v0.6.x）向三层 Vault->Campaign->Run 的无损自动迁移器。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
import shutil

from engine.storage.atomic_io import safe_read_json, safe_read_yaml
from engine.storage.campaign_store import create_campaign, resolve_campaign_dir
from engine.storage.vault_store import (
    compute_file_sha256,
    index_vault_media,
    init_or_load_vault,
    is_vault_root,
    save_vault_meta,
    upsert_asset_visual_analysis,
)


def detect_workspace_layout(root: Path) -> str:
    """识别目录形态：vault_v2 | legacy_v1 | empty。"""
    p = Path(root).resolve()
    if is_vault_root(p):
        return "vault_v2"
    if (p / "video-workflow" / "production" / "brief.yaml").is_file() or (p / "production" / "brief.yaml").is_file():
        return "legacy_v1"
    return "empty"


def _resolve_legacy_prod(root: Path) -> Path:
    cand = root / "video-workflow" / "production"
    return cand if cand.is_dir() else (root / "production")


def migrate_legacy_workspace(workspace_root: Path) -> Dict[str, Any]:
    """无损迁移旧工作区至 Vault + campaigns/default/，完整复用已有 media-audit 识意缓存零浪费。"""
    root = Path(workspace_root).resolve()
    layout = detect_workspace_layout(root)
    if layout == "vault_v2":
        return {"migrated": False, "layout": "vault_v2", "vault_root": str(root)}

    prod = _resolve_legacy_prod(root)
    brief = safe_read_yaml(prod / "brief.yaml", default={})
    if not isinstance(brief, dict):
        brief = {}

    proj_name = str(brief.get("production_id") or root.name)
    meta = init_or_load_vault(root, name=proj_name)
    meta.migrated_from_legacy = True
    save_vault_meta(root, meta)

    # 1. 若旧 brief 指向外部或内部 media 目录，确保本地 media/ 有只读副本供 Vault 索引
    legacy_media_raw = str((brief.get("media") or {}).get("input") or "").strip()
    vault_media = root / "media"
    if legacy_media_raw:
        src_media = Path(legacy_media_raw)
        if src_media.is_dir() and src_media.resolve() != vault_media.resolve():
            for entry in sorted(src_media.iterdir()):
                if entry.is_file():
                    dest = vault_media / entry.name
                    if not dest.exists():
                        shutil.copy2(entry, dest)

    # 2. 索引素材并回填旧 media-audit.json 的视觉识意结果（按 SHA256 零重复消耗 Token）
    index_vault_media(root, cache_objects=True)
    migrated_vision_count = 0
    audit_doc = safe_read_json(prod / "media-audit.json", default=None)
    if isinstance(audit_doc, dict):
        assets_blk = audit_doc.get("assets") or {}
        for cat in ("image", "video"):
            for item in assets_blk.get(cat) or []:
                if not isinstance(item, dict):
                    continue
                fname = str(item.get("filename") or "").strip()
                desc = str(item.get("semantic_description") or "").strip()
                va = item.get("visual_analysis") if isinstance(item.get("visual_analysis"), dict) else None
                cand_file = vault_media / fname
                if fname and (desc or va) and cand_file.is_file():
                    digest = compute_file_sha256(cand_file)
                    if upsert_asset_visual_analysis(
                        root,
                        digest,
                        semantic_description=desc,
                        visual_analysis=va,
                        width=int(item.get("width") or 0),
                        height=int(item.get("height") or 0),
                    ):
                        migrated_vision_count += 1

    # 3. 创建 default 企划并无损复制旧对话历史
    editing = brief.get("editing") or {}
    fmt = brief.get("format") or {}
    cfg = create_campaign(
        root,
        name="默认宣发企划",
        campaign_id="default",
        aspect=str(fmt.get("aspect_mode") or "auto"),
        style_id=str(editing.get("skill") or "cinema-director-vibe"),
        fx_styles=list(editing.get("fx_styles") or [editing.get("fx_style") or "auto"]),
        set_active=True,
    )
    cdir = resolve_campaign_dir(root, cfg.campaign_id)
    for fname in ("director-chat.json", "director-proposals.json"):
        src_f = prod / fname
        if src_f.is_file():
            shutil.copy2(src_f, cdir / fname)

    return {
        "migrated": True,
        "layout": "vault_v2",
        "vault_root": str(root),
        "default_campaign_id": cfg.campaign_id,
        "reused_vision_count": migrated_vision_count,
    }
