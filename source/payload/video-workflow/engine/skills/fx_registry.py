"""FX 场景特效风格库服务：列表、创建/更新、标准 JSON 包导出与导入。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List
import json
import re

from engine.fx_library import get_fx_style, list_fx_styles, resolve_fx_library_dir
from engine.storage.atomic_io import (
    atomic_write_json,
    atomic_write_text,
    atomic_write_yaml,
    safe_read_yaml,
)


def list_fx_cards(workflow_root: Path) -> List[Dict[str, Any]]:
    """列出全部已注册的 FX 场景特效风格卡片（含完整预设与 fx-skill.md 正文）。"""
    cards: List[Dict[str, Any]] = []
    for entry in list_fx_styles(workflow_root):
        md = entry.load_skill_text()
        cards.append(
            {
                "id": entry.style_id,
                "display_name": entry.display_name,
                "domain_tags": list(entry.domain_tags),
                "summary": entry.summary,
                "preset": entry.load_preset(),
                "skill_markdown": md,
                "skill_md": md,
            }
        )
    return cards


def save_custom_fx_style(workflow_root: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    """创建或更新自定义 FX 特效风格包，并原子注册至 fx-library/registry.yaml。"""
    raw_id = str(payload.get("id") or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,48}", raw_id):
        raise ValueError("风格 ID 须由小写字母、数字、短横线或下划线组成（2~49 字符）")

    display_name = str(payload.get("display_name") or raw_id).strip()
    domain = str(payload.get("domain") or "自定义风格").strip()
    summary = str(payload.get("summary") or "用户自定义场景特效风格").strip()
    keywords = payload.get("keywords")
    if isinstance(keywords, str):
        kw_list = [k.strip() for k in re.split(r"[,，\s]+", keywords) if k.strip()]
    elif isinstance(keywords, list):
        kw_list = [str(k).strip() for k in keywords if str(k).strip()]
    else:
        kw_list = [raw_id]

    preset = payload.get("preset") if isinstance(payload.get("preset"), dict) else {}
    preset.setdefault("id", raw_id)
    preset.setdefault("theme_family", "cyber_telemetry")
    preset.setdefault("palette", {"bg": "#080D1A", "accent": "#38BDF8", "secondary": "#818CF8", "text": "#F8FAFC"})
    preset.setdefault("background_geometry", "terrain_radar")
    preset.setdefault("particle_mode", "vortex")
    preset.setdefault("spring_physics", {"damping": 18, "stiffness": 150, "mass": 0.9})
    preset.setdefault("bloom_intensity", 1.1)

    skill_md = str(payload.get("skill_md") or "").strip()
    if not skill_md:
        skill_md = f"# FX Skill: {display_name} (`{raw_id}`)\n\n## 视觉母题\n- {summary}\n"

    fx_root = resolve_fx_library_dir(workflow_root)
    style_dir = fx_root / raw_id
    style_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(style_dir / "fx-skill.md", skill_md)
    atomic_write_json(style_dir / "lookdev-preset.json", preset)

    reg_path = fx_root / "registry.yaml"
    reg = safe_read_yaml(reg_path, default={})
    if not isinstance(reg, dict):
        reg = {"version": 1, "styles": []}
    styles_list = reg.setdefault("styles", [])
    entry_doc = {
        "id": raw_id,
        "display_name": display_name,
        "domain": domain,
        "summary": summary,
        "keywords": kw_list,
    }
    replaced = False
    for idx, item in enumerate(styles_list):
        if isinstance(item, dict) and item.get("id") == raw_id:
            styles_list[idx] = entry_doc
            replaced = True
            break
    if not replaced:
        styles_list.append(entry_doc)
    atomic_write_yaml(reg_path, reg)

    return {
        "saved": True,
        "fx_style": {
            "id": raw_id,
            "display_name": display_name,
            "domain": domain,
            "summary": summary,
            "keywords": kw_list,
            "preset": preset,
            "skill_md": skill_md,
        },
    }


def export_fx_style(workflow_root: Path, style_id: str) -> Dict[str, Any]:
    """导出标准 fx_skill_package_v1 JSON 风格包定义。"""
    entry = get_fx_style(workflow_root, style_id)
    if entry is None:
        raise FileNotFoundError(f"未找到 FX 风格包: {style_id}")
    md = entry.load_skill_text()
    return {
        "schema": "fx_skill_package_v1",
        "id": entry.style_id,
        "display_name": entry.display_name,
        "domain_tags": list(entry.domain_tags),
        "summary": entry.summary,
        "preset": entry.load_preset(),
        "skill_markdown": md,
        "skill_md": md,
    }


def import_fx_style(workflow_root: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    """导入 JSON 格式的 FX 风格包（支持 package 字段或直接传包体）。"""
    pkg = payload.get("package") if isinstance(payload.get("package"), dict) else payload
    if isinstance(pkg, str):
        pkg = json.loads(pkg)
    if not isinstance(pkg, dict) or not pkg.get("id"):
        raise ValueError("导入的 FX Skill 包缺少必填字段 `id`")
    return save_custom_fx_style(workflow_root, pkg)
