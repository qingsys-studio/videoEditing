"""L1 存储层：VaultStore —— 产品级只读素材库、SHA256 跨企划视觉索引、对象软保护与连拍自动归组。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import hashlib
import re
import shutil

from engine.contracts.run_models import utc_now_iso
from engine.contracts.vault_models import (
    VAULT_SCHEMA_VERSION,
    AssetIndexEntry,
    SequenceGroup,
    VaultMeta,
)
from engine.storage.atomic_io import atomic_write_json, safe_read_json

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
_SEQ_PATTERN = re.compile(r"^(.+?)[_\-\s]?(\d{2,4})$")


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def is_vault_root(root: Path) -> bool:
    return (Path(root) / "vault-meta.json").is_file()


def init_or_load_vault(vault_root: Path, name: str = "") -> VaultMeta:
    """初始化或加载产品 Vault 目录结构（严格确保 media/、cache/objects/、cache/perception/、campaigns/ 就绪）。"""
    root = Path(vault_root).resolve()
    (root / "media").mkdir(parents=True, exist_ok=True)
    (root / "cache" / "objects").mkdir(parents=True, exist_ok=True)
    (root / "cache" / "perception").mkdir(parents=True, exist_ok=True)
    (root / "campaigns").mkdir(parents=True, exist_ok=True)

    meta_path = root / "vault-meta.json"
    if meta_path.is_file():
        raw = safe_read_json(meta_path, default={})
        if isinstance(raw, dict) and raw.get("vault_id"):
            return VaultMeta(
                vault_id=str(raw["vault_id"]),
                name=str(raw.get("name") or root.name),
                created_at=str(raw.get("created_at") or utc_now_iso()),
                schema_version=str(raw.get("schema_version") or VAULT_SCHEMA_VERSION),
                active_campaign_id=str(raw.get("active_campaign_id") or "default"),
                migrated_from_legacy=bool(raw.get("migrated_from_legacy", False)),
            )

    slug = re.sub(r"[^a-zA-Z0-9_\-]+", "_", (name or root.name).strip()).strip("_") or "vault"
    meta = VaultMeta(
        vault_id=f"vault_{slug.lower()[:32]}",
        name=(name or root.name).strip() or "未命名产品库",
        created_at=utc_now_iso(),
    )
    atomic_write_json(meta_path, meta.to_dict())
    if not (root / "asset-index.json").is_file():
        atomic_write_json(
            root / "asset-index.json",
            {"schema_version": VAULT_SCHEMA_VERSION, "updated_at": utc_now_iso(), "assets": {}, "sequence_groups": []},
        )
    return meta


def save_vault_meta(vault_root: Path, meta: VaultMeta) -> None:
    atomic_write_json(Path(vault_root).resolve() / "vault-meta.json", meta.to_dict())


def load_asset_index(vault_root: Path) -> Dict[str, Any]:
    path = Path(vault_root).resolve() / "asset-index.json"
    raw = safe_read_json(path, default=None)
    if isinstance(raw, dict) and isinstance(raw.get("assets"), dict):
        raw.setdefault("sequence_groups", [])
        return raw
    return {"schema_version": VAULT_SCHEMA_VERSION, "updated_at": utc_now_iso(), "assets": {}, "sequence_groups": []}


def ensure_object_cache(vault_root: Path, src_file: Path, sha256_hex: Optional[str] = None) -> str:
    """按 SHA256 将源素材软备份至 cache/objects/，防止用户删除 media/ 原图后历史 Run 回看损坏。"""
    root = Path(vault_root).resolve()
    digest = sha256_hex or compute_file_sha256(src_file)
    ext = src_file.suffix.lower() or ".bin"
    rel = f"cache/objects/{digest}{ext}"
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file():
        shutil.copy2(src_file, dest)
    return rel


def auto_detect_sequence_groups(assets_by_hash: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按文件名数字后缀（如 island_01.png, island_02.png）自动归组同功能连拍序列。"""
    buckets: Dict[str, List[tuple[int, str, str]]] = {}
    for digest, item in assets_by_hash.items():
        if item.get("soft_deleted") or item.get("kind") != "image":
            continue
        fname = str(item.get("filename") or "")
        stem = Path(fname).stem
        m = _SEQ_PATTERN.match(stem)
        if not m:
            continue
        prefix = m.group(1).strip("_- ").lower()
        seq_num = int(m.group(2))
        if prefix:
            buckets.setdefault(prefix, []).append((seq_num, digest, fname))

    groups: List[Dict[str, Any]] = []
    for prefix, rows in sorted(buckets.items()):
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: (r[0], r[2]))
        grp = SequenceGroup(
            group_id=f"seq_{re.sub(r'[^a-z0-9_]+', '_', prefix)[:28]}",
            label=f"{prefix} ({len(rows)} 帧连拍)",
            asset_hashes=[r[1] for r in rows],
            filenames=[r[2] for r in rows],
            auto_grouped=True,
        )
        groups.append(grp.to_dict())
    return groups


def index_vault_media(vault_root: Path, *, cache_objects: bool = True) -> Dict[str, Any]:
    """扫描 Vault/media/（只读）并更新 SHA256 asset-index.json，完整复用已有视觉识意缓存。"""
    root = Path(vault_root).resolve()
    init_or_load_vault(root)
    media_dir = root / "media"
    index_doc = load_asset_index(root)
    assets: Dict[str, Dict[str, Any]] = dict(index_doc.get("assets") or {})

    seen_hashes = set()
    for entry in sorted(media_dir.rglob("*")):
        if not entry.is_file():
            continue
        ext = entry.suffix.lower()
        if ext in _IMAGE_EXTS:
            kind = "image"
        elif ext in _VIDEO_EXTS:
            kind = "video"
        else:
            continue

        digest = compute_file_sha256(entry)
        seen_hashes.add(digest)
        rel = str(entry.relative_to(media_dir)).replace("\\", "/")
        existing = assets.get(digest) if isinstance(assets.get(digest), dict) else {}
        cached_rel = str(existing.get("cached_object_rel") or "")
        if cache_objects and (not cached_rel or not (root / cached_rel).is_file()):
            cached_rel = ensure_object_cache(root, entry, sha256_hex=digest)

        item = AssetIndexEntry(
            sha256=digest,
            filename=entry.name,
            relative_path=rel,
            kind=kind,
            size_bytes=entry.stat().st_size,
            width=int(existing.get("width") or 0),
            height=int(existing.get("height") or 0),
            semantic_description=str(existing.get("semantic_description") or ""),
            visual_analysis=dict(existing.get("visual_analysis") or {}),
            cached_object_rel=cached_rel,
            perception_cache_rel=str(existing.get("perception_cache_rel") or ""),
            soft_deleted=False,
            indexed_at=str(existing.get("indexed_at") or utc_now_iso()),
        )
        assets[digest] = item.to_dict()

    # 软删除保护：media/ 中已移除的文件标记 soft_deleted=True，但保留 cache/objects/ 供历史 Run 回看
    for digest, item in assets.items():
        if digest not in seen_hashes and isinstance(item, dict):
            item["soft_deleted"] = True

    # 保留用户手动调整的分组，刷新自动分组
    manual_groups = [g for g in (index_doc.get("sequence_groups") or []) if isinstance(g, dict) and not g.get("auto_grouped", True)]
    auto_groups = auto_detect_sequence_groups(assets)
    updated = {
        "schema_version": VAULT_SCHEMA_VERSION,
        "updated_at": utc_now_iso(),
        "assets": assets,
        "sequence_groups": manual_groups + auto_groups,
    }
    atomic_write_json(root / "asset-index.json", updated)
    return updated


def upsert_asset_visual_analysis(
    vault_root: Path,
    sha256_hex: str,
    *,
    semantic_description: str,
    visual_analysis: Optional[Dict[str, Any]] = None,
    width: int = 0,
    height: int = 0,
) -> bool:
    """将多模态识意结果按 SHA256 写入共享索引，后续所有 Campaign 直接复用零重复消耗 Token。"""
    root = Path(vault_root).resolve()
    index_doc = load_asset_index(root)
    assets = index_doc.get("assets") or {}
    entry = assets.get(sha256_hex)
    if not isinstance(entry, dict):
        return False
    entry["semantic_description"] = semantic_description
    if isinstance(visual_analysis, dict):
        entry["visual_analysis"] = visual_analysis
    if width > 0:
        entry["width"] = int(width)
    if height > 0:
        entry["height"] = int(height)
    index_doc["updated_at"] = utc_now_iso()
    atomic_write_json(root / "asset-index.json", index_doc)
    return True


def save_perception_curve(vault_root: Path, sha256_hex: str, payload: Dict[str, Any]) -> str:
    """将大体积逐帧分析曲线独立落盘于 cache/perception/<sha256>.json，保持 asset-index.json 轻量。"""
    root = Path(vault_root).resolve()
    rel = f"cache/perception/{sha256_hex}.json"
    atomic_write_json(root / rel, payload)
    index_doc = load_asset_index(root)
    entry = (index_doc.get("assets") or {}).get(sha256_hex)
    if isinstance(entry, dict):
        entry["perception_cache_rel"] = rel
        index_doc["updated_at"] = utc_now_iso()
        atomic_write_json(root / "asset-index.json", index_doc)
    return rel


def load_perception_curve(vault_root: Path, sha256_hex: str) -> Optional[Dict[str, Any]]:
    path = Path(vault_root).resolve() / "cache" / "perception" / f"{sha256_hex}.json"
    raw = safe_read_json(path, default=None)
    return raw if isinstance(raw, dict) else None
