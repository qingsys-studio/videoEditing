"""L1 存储层：CampaignStore —— 管理同一产品 Vault 下多个完全隔离的宣发企划（Campaign）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import re
import uuid

from engine.contracts.run_models import utc_now_iso
from engine.contracts.vault_models import CampaignConfig, normalize_content_locale
from engine.storage.atomic_io import atomic_write_json, atomic_write_yaml, safe_read_yaml
from engine.storage.vault_store import init_or_load_vault, save_vault_meta


def resolve_campaign_dir(vault_root: Path, campaign_id: str) -> Path:
    return Path(vault_root).resolve() / "campaigns" / campaign_id


def _slugify_campaign(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "_", (raw or "").strip()).strip("_").lower()
    if cleaned:
        return cleaned[:32]
    return f"camp_{uuid.uuid4().hex[:8]}"


def create_campaign(
    vault_root: Path,
    *,
    name: str,
    campaign_id: Optional[str] = None,
    aspect: str = "auto",
    style_id: str = "cinema-director-vibe",
    fx_styles: Optional[List[str]] = None,
    content_locale: str = "auto",
    track_mode: str = "world_multicam",
    set_active: bool = True,
) -> CampaignConfig:
    """在指定产品 Vault 下创建一个独立企划（独立配置、独立对话、独立 Run 历史）。"""
    root = Path(vault_root).resolve()
    meta = init_or_load_vault(root)
    cid = _slugify_campaign(campaign_id or name)
    cdir = resolve_campaign_dir(root, cid)
    if cdir.exists() and not campaign_id:
        cid = f"{cid}_{uuid.uuid4().hex[:4]}"
        cdir = resolve_campaign_dir(root, cid)

    (cdir / "runs").mkdir(parents=True, exist_ok=True)
    cfg = CampaignConfig(
        campaign_id=cid,
        name=(name or cid).strip(),
        created_at=utc_now_iso(),
        aspect=aspect or "auto",
        style_id=style_id or "cinema-director-vibe",
        fx_styles=list(fx_styles) if fx_styles else ["auto"],
        content_locale=normalize_content_locale(content_locale),
        track_mode=track_mode if track_mode in ("fast_promo_track", "world_multicam") else "world_multicam",
    )
    atomic_write_yaml(cdir / "campaign-config.yaml", cfg.to_dict())
    if not (cdir / "director-chat.json").is_file():
        atomic_write_json(cdir / "director-chat.json", [])
    if not (cdir / "director-proposals.json").is_file():
        atomic_write_json(cdir / "director-proposals.json", [])

    if set_active:
        meta.active_campaign_id = cid
        save_vault_meta(root, meta)
    return cfg


def load_campaign_config(vault_root: Path, campaign_id: str) -> Optional[CampaignConfig]:
    cdir = resolve_campaign_dir(vault_root, campaign_id)
    raw = safe_read_yaml(cdir / "campaign-config.yaml", default=None)
    if not isinstance(raw, dict) or not raw.get("campaign_id"):
        return None
    return CampaignConfig(
        campaign_id=str(raw["campaign_id"]),
        name=str(raw.get("name") or raw["campaign_id"]),
        created_at=str(raw.get("created_at") or utc_now_iso()),
        aspect=str(raw.get("aspect") or "auto"),
        style_id=str(raw.get("style_id") or "cinema-director-vibe"),
        fx_styles=list(raw.get("fx_styles") or ["auto"]),
        content_locale=normalize_content_locale(raw.get("content_locale")),
        track_mode=str(raw.get("track_mode") or "world_multicam"),
        subtitle_style=str(raw.get("subtitle_style") or "auto"),
        burn_subtitles=bool(raw.get("burn_subtitles", True)),
        voice_mode=str(raw.get("voice_mode") or "tts"),
        notes=str(raw.get("notes") or ""),
    )


def save_campaign_config(vault_root: Path, cfg: CampaignConfig) -> Path:
    cdir = resolve_campaign_dir(vault_root, cfg.campaign_id)
    cdir.mkdir(parents=True, exist_ok=True)
    path = cdir / "campaign-config.yaml"
    atomic_write_yaml(path, cfg.to_dict())
    return path


def list_campaigns(vault_root: Path) -> List[Dict[str, Any]]:
    """列出该产品 Vault 下的全部宣发企划（按创建时间倒序）。"""
    root = Path(vault_root).resolve()
    camps_root = root / "campaigns"
    if not camps_root.is_dir():
        return []
    meta = init_or_load_vault(root)
    out: List[Dict[str, Any]] = []
    for entry in sorted(camps_root.iterdir()):
        if not entry.is_dir():
            continue
        cfg = load_campaign_config(root, entry.name)
        if cfg is None:
            continue
        runs_dir = entry / "runs"
        run_count = len([p for p in runs_dir.iterdir() if p.is_dir()]) if runs_dir.is_dir() else 0
        row = cfg.to_dict()
        row["is_active"] = cfg.campaign_id == meta.active_campaign_id
        row["run_count"] = run_count
        out.append(row)
    out.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return out


def set_active_campaign(vault_root: Path, campaign_id: str) -> CampaignConfig:
    """切换当前活跃企划（不污染其他企划的对话、配置与 Run）。"""
    root = Path(vault_root).resolve()
    cfg = load_campaign_config(root, campaign_id)
    if cfg is None:
        raise FileNotFoundError(f"未找到企划: {campaign_id}")
    meta = init_or_load_vault(root)
    meta.active_campaign_id = cfg.campaign_id
    save_vault_meta(root, meta)
    return cfg


def ensure_default_campaign(vault_root: Path) -> CampaignConfig:
    """确保 Vault 至少存在一个可用活跃企划。"""
    root = Path(vault_root).resolve()
    meta = init_or_load_vault(root)
    existing = load_campaign_config(root, meta.active_campaign_id)
    if existing is not None:
        return existing
    camps = list_campaigns(root)
    if camps:
        return set_active_campaign(root, str(camps[0]["campaign_id"]))
    return create_campaign(root, name="默认宣发企划", campaign_id="default", set_active=True)
