"""L0 纯契约：Vault -> Campaign -> Run 三层存储与序列分组数据模型（零外部依赖）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


VAULT_SCHEMA_VERSION = "2.0"
VALID_UI_LOCALES = ("zh-CN", "en-US")
VALID_CONTENT_LOCALES = ("auto", "zh-CN", "en-US")


@dataclass
class VaultMeta:
    """产品资产库顶层元信息（vault-meta.json）。"""

    vault_id: str
    name: str
    created_at: str
    schema_version: str = VAULT_SCHEMA_VERSION
    active_campaign_id: str = "default"
    migrated_from_legacy: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SequenceGroup:
    """同功能连拍 PNG 序列分组定义（避免把无关单图误算 diff_bbox）。"""

    group_id: str
    label: str
    asset_hashes: List[str] = field(default_factory=list)
    filenames: List[str] = field(default_factory=list)
    auto_grouped: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AssetIndexEntry:
    """按文件 SHA256 跨企划共享的轻量视觉索引条目（大曲线外置 cache/perception/）。"""

    sha256: str
    filename: str
    relative_path: str
    kind: str  # image | video
    size_bytes: int = 0
    width: int = 0
    height: int = 0
    semantic_description: str = ""
    visual_analysis: Dict[str, Any] = field(default_factory=dict)
    cached_object_rel: str = ""
    perception_cache_rel: str = ""
    soft_deleted: bool = False
    indexed_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CampaignConfig:
    """单次宣发企划配置（campaigns/<campaign_id>/campaign-config.yaml）。"""

    campaign_id: str
    name: str
    created_at: str
    aspect: str = "auto"
    style_id: str = "cinema-director-vibe"
    fx_styles: List[str] = field(default_factory=lambda: ["auto"])
    content_locale: str = "auto"
    track_mode: str = "world_multicam"  # fast_promo_track | world_multicam
    subtitle_style: str = "auto"
    burn_subtitles: bool = True
    voice_mode: str = "tts"
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def normalize_ui_locale(raw: Optional[str]) -> str:
    val = str(raw or "").strip()
    if val in VALID_UI_LOCALES:
        return val
    if val.lower().startswith("en"):
        return "en-US"
    return "zh-CN"


def normalize_content_locale(raw: Optional[str]) -> str:
    val = str(raw or "").strip()
    if val in VALID_CONTENT_LOCALES:
        return val
    if val.lower().startswith("en"):
        return "en-US"
    if val.lower().startswith("zh"):
        return "zh-CN"
    return "auto"
