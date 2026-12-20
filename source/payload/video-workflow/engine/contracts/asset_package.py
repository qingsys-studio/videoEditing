"""ClipForge 统一资产包契约（ClipForge Asset Package Schema v1）。

覆盖资产库全部 6 大类（7 个细分子类型），提供统一的信封结构、ID 规范化与强校验，
零外部 IO 依赖，严守 contracts 层纯净单向依赖。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import re

ASSET_SCHEMA_VERSION = "1.0"

ASSET_TYPES: Tuple[str, ...] = (
    "visual_block",
    "subtitle_style",
    "audio_bgm",
    "audio_voice",
    "fx_style",
    "narrative_style",
    "three_vault",
)

ASSET_TYPE_LABELS: Dict[str, str] = {
    "visual_block": "画面积木",
    "subtitle_style": "动效字幕",
    "audio_bgm": "背景配乐",
    "audio_voice": "配音音色",
    "fx_style": "色调与氛围",
    "narrative_style": "节奏与讲法",
    "three_vault": "3D 灵感与模型",
}


def sanitize_asset_id(raw: str, fallback: str = "custom-asset") -> str:
    """将任意名称归一化为安全的字母数字连字符 ID。"""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(raw or "").strip().lower()).strip("-_")
    return cleaned[:64] or fallback


def build_asset_envelope(
    *,
    asset_type: str,
    asset_id: str,
    name: str,
    payload: Dict[str, Any],
    description: str = "",
    version: str = "1.0.0",
    author: str = "ClipForge Studio",
    license_name: str = "Custom",
    tags: Optional[List[str]] = None,
    files: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """构造标准 ClipForge Asset Package v1 信封对象。"""
    if asset_type not in ASSET_TYPES:
        raise ValueError(f"不支持的资产类型: {asset_type}（允许: {', '.join(ASSET_TYPES)}）")
    safe_id = sanitize_asset_id(asset_id)
    return {
        "schema_version": ASSET_SCHEMA_VERSION,
        "asset_type": asset_type,
        "id": safe_id,
        "name": str(name or safe_id).strip(),
        "description": str(description or "").strip(),
        "version": str(version or "1.0.0").strip(),
        "author": str(author or "ClipForge Studio").strip(),
        "license": str(license_name or "Custom").strip(),
        "tags": [str(t).strip() for t in (tags or []) if str(t).strip()][:12],
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "payload": dict(payload or {}),
        "files": list(files or []),
    }


def validate_asset_envelope(envelope: Any) -> Tuple[bool, List[str]]:
    """校验导入的资产包信封是否符合 ClipForge Asset Package v1 规范。"""
    errors: List[str] = []
    if not isinstance(envelope, dict):
        return False, ["资产包根节点必须为 JSON 对象"]

    schema_ver = str(envelope.get("schema_version") or "").strip()
    if schema_ver and not schema_ver.startswith("1."):
        errors.append(f"不支持的资产包协议版本: {schema_ver}")

    asset_type = str(envelope.get("asset_type") or "").strip()
    if asset_type not in ASSET_TYPES:
        errors.append(f"无效或缺失 asset_type: {asset_type!r}")

    asset_id = str(envelope.get("id") or "").strip()
    if not asset_id:
        errors.append("缺少资产 id")

    name = str(envelope.get("name") or "").strip()
    if not name:
        errors.append("缺少资产 name")

    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        errors.append("payload 必须为对象")

    files = envelope.get("files")
    if files is not None and not isinstance(files, list):
        errors.append("files 字段必须为数组")

    return len(errors) == 0, errors
