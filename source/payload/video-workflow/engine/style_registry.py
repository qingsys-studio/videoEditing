"""L2 风格注册与路径解耦解析器。

优先从独立引擎目录 ``video-workflow/styles/`` 加载 L2 风格包，
同时向后兼容历史 Cursor 路径 ``.cursor/skills/video-editing/``。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import re

import yaml


class StyleRegistryError(Exception):
    """风格注册表通用异常。"""


class StyleNotFoundError(StyleRegistryError):
    """请求的风格 ID 未在任何合法路径中找到。"""


@dataclass(frozen=True)
class StyleDescriptor:
    """已解析的 L2 风格包元信息与路径绑定。"""

    style_id: str
    display_name: str
    description: str
    root_dir: Path
    source_kind: str  # "standalone_styles" | "legacy_cursor_skills"
    skill_md_path: Path
    style_profile_path: Path
    capability_policy_path: Path
    references_dir: Path
    profile: Dict[str, Any]
    capability_policy: Dict[str, Any]

    def to_summary_dict(self) -> Dict[str, Any]:
        """转换为适合 CLI / 桌面端消费的精简摘要字典。"""
        identity = self.profile.get("identity") or {}
        format_adapt = self.profile.get("format_adaptation") or {}
        taste_profile = self.profile.get("taste_profile") or {}
        taste_axes = self.profile.get("taste_axes") or {}
        return {
            "style_id": self.style_id,
            "display_name": self.display_name,
            "description": self.description,
            "source_kind": self.source_kind,
            "root_dir": str(self.root_dir),
            "core_feeling": identity.get("core_feeling", ""),
            "typical_duration_hint": format_adapt.get("typical_duration_hint", ""),
            "taste_profile": taste_profile,
            "taste_axes": taste_axes,
            "files": {
                "skill_md": str(self.skill_md_path),
                "style_profile": str(self.style_profile_path),
                "capability_policy": str(self.capability_policy_path),
                "references_dir": str(self.references_dir),
            },
        }


def default_workflow_root() -> Path:
    """返回当前 engine 模块所属的 video-workflow 根目录。"""
    return Path(__file__).resolve().parent.parent


def _parse_frontmatter(skill_md_text: str) -> Dict[str, str]:
    """解析 SKILL.md 顶部的 YAML Frontmatter。"""
    match = re.match(r"^---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", skill_md_text, re.DOTALL)
    if not match:
        return {}
    raw = yaml.safe_load(match.group(1))
    if not isinstance(raw, dict):
        return {}
    return {str(k): "" if v is None else str(v) for k, v in raw.items()}


def _load_yaml_dict(path: Path) -> Dict[str, Any]:
    """安全加载 YAML 文件为字典，不存在或为空时返回空字典。"""
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _build_search_roots(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
) -> List[Tuple[Path, str]]:
    """构造按优先级排序的风格搜索目录列表（先独立路径，后 Cursor 兼容路径）。"""
    candidates: List[Tuple[Path, str]] = []
    seen: set[str] = set()

    def _add(path: Path, kind: str) -> None:
        key = str(path.resolve()) if path.exists() else str(path)
        norm_key = key.lower()
        if norm_key not in seen:
            seen.add(norm_key)
            candidates.append((path, kind))

    ws = Path(workspace_root).resolve() if workspace_root is not None else None
    wf = Path(workflow_root).resolve() if workflow_root is not None else default_workflow_root()

    # 1. 优先：目标工作区下的独立 styles 目录
    if ws is not None:
        _add(ws / "video-workflow" / "styles", "standalone_styles")
    # 2. 次优：当前引擎内置的 video-workflow/styles 目录
    _add(wf / "styles", "standalone_styles")
    # 3. 向后兼容：目标工作区下的 .cursor/skills/video-editing 目录
    if ws is not None:
        _add(ws / ".cursor" / "skills" / "video-editing", "legacy_cursor_skills")
    # 4. 向后兼容：payload 根目录下的 .cursor/skills/video-editing 目录
    _add(wf.parent / ".cursor" / "skills" / "video-editing", "legacy_cursor_skills")

    return candidates


def _load_style_from_dir(style_dir: Path, source_kind: str) -> Optional[StyleDescriptor]:
    """从单个风格目录加载 StyleDescriptor；若缺少必要契约文件则返回 None。"""
    skill_md = style_dir / "SKILL.md"
    profile_yaml = style_dir / "style-profile.yaml"
    policy_yaml = style_dir / "capability-policy.yaml"
    refs_dir = style_dir / "references"

    if not skill_md.is_file() or not profile_yaml.is_file():
        return None

    skill_text = skill_md.read_text(encoding="utf-8")
    fm = _parse_frontmatter(skill_text)
    profile = _load_yaml_dict(profile_yaml)
    policy = _load_yaml_dict(policy_yaml)

    style_id = str(profile.get("style_id") or fm.get("name") or style_dir.name).strip()
    identity = profile.get("identity") or {}
    display_name = str(
        fm.get("display_name") or identity.get("name") or style_id
    ).strip()
    description = str(fm.get("description") or identity.get("primary_goal") or "").strip()

    return StyleDescriptor(
        style_id=style_id,
        display_name=display_name,
        description=description,
        root_dir=style_dir.resolve(),
        source_kind=source_kind,
        skill_md_path=skill_md.resolve(),
        style_profile_path=profile_yaml.resolve(),
        capability_policy_path=policy_yaml.resolve(),
        references_dir=refs_dir.resolve(),
        profile=profile,
        capability_policy=policy,
    )


def discover_styles(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
) -> List[StyleDescriptor]:
    """按优先级扫描所有已安装 L2 风格包，相同 style_id 仅保留最高优先级来源。"""
    found: Dict[str, StyleDescriptor] = {}
    for root, source_kind in _build_search_roots(workspace_root, workflow_root):
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir():
                continue
            desc = _load_style_from_dir(child, source_kind)
            if desc is None:
                continue
            if desc.style_id not in found:
                found[desc.style_id] = desc
    return sorted(found.values(), key=lambda d: d.style_id)


def resolve_style(
    style_id: str,
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
) -> StyleDescriptor:
    """按 style_id 解析单个 L2 风格包，找不到时抛出 StyleNotFoundError。"""
    target = style_id.strip()
    if not target:
        raise StyleNotFoundError("style_id 不能为空")

    for desc in discover_styles(workspace_root=workspace_root, workflow_root=workflow_root):
        if desc.style_id == target:
            return desc

    available = [
        d.style_id for d in discover_styles(workspace_root=workspace_root, workflow_root=workflow_root)
    ]
    raise StyleNotFoundError(
        f"未找到 L2 风格 '{target}'。当前可用风格: {', '.join(available) if available else '(无)'}"
    )


def get_search_roots_info(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
) -> Sequence[Dict[str, Any]]:
    """返回风格搜索路径及其存在状态，用于 Preflight 诊断。"""
    result = []
    for root, kind in _build_search_roots(workspace_root, workflow_root):
        result.append(
            {
                "path": str(root),
                "source_kind": kind,
                "exists": root.is_dir(),
            }
        )
    return result
