"""将全局 canonical-subtitle-cues.json 按单镜时间窗切片为 MotionStudio 2D 动效字幕输入。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.contracts.subtitle_styles import get_subtitle_style, resolve_subtitle_style_for_paradigm
from engine.storage.atomic_io import safe_read_json


def load_run_subtitle_cues(work_dir: Path) -> List[Dict[str, Any]]:
    """读取当前 Run 的权威字幕事件列表。"""
    cues_path = work_dir / "canonical-subtitle-cues.json"
    if not cues_path.is_file():
        return []
    doc = safe_read_json(cues_path, default={})
    cues = doc.get("cues") if isinstance(doc, dict) else []
    return [c for c in cues if isinstance(c, dict)] if isinstance(cues, list) else []


def resolve_subtitle_spec_dict(style_id: str, workflow_root: Optional[Path] = None) -> Dict[str, Any]:
    """解析内置或用户导入的字幕花样完整配置对象。"""
    key = (style_id or "").strip().lower()
    if workflow_root is not None and key:
        custom_file = workflow_root / "runtime" / "custom-assets" / "subtitle_styles" / f"{key}.json"
        if custom_file.is_file():
            doc = safe_read_json(custom_file, default=None)
            if isinstance(doc, dict):
                return doc
    return get_subtitle_style(key).to_dict()


def build_shot_subtitle_overlay(
    all_cues: List[Dict[str, Any]],
    shot_start_sec: float,
    shot_duration_sec: float,
    stage_container: str,
    requested_style: str = "auto",
    enabled: bool = True,
    hide_bottom_subtitle: bool = False,
    font_size: Optional[int] = None,
    requested_effect: str = "auto",
    workflow_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """为单个镜头截取相对时间窗内的字幕与词级时间戳，并透传完整花样、字号与动态特效。"""
    if not enabled or hide_bottom_subtitle or not all_cues:
        return {"enabled": False, "style_id": "modern_outline", "cues": []}

    shot_end = shot_start_sec + shot_duration_sec
    rel_cues: List[Dict[str, Any]] = []
    for c in all_cues:
        c_start = float(c.get("start") if c.get("start") is not None else (c.get("start_sec") or 0.0))
        c_end = float(c.get("end") if c.get("end") is not None else (c.get("end_sec") or 0.0))
        if c_end <= shot_start_sec or c_start >= shot_end:
            continue
        rel_start = round(max(0.0, c_start - shot_start_sec), 3)
        rel_end = round(min(shot_duration_sec, c_end - shot_start_sec), 3)
        if rel_end - rel_start < 0.08:
            continue
        words_out: List[Dict[str, Any]] = []
        for w in c.get("words") or []:
            if not isinstance(w, dict):
                continue
            ws = round(max(0.0, float(w.get("start") or 0.0) - shot_start_sec), 3)
            we = round(min(shot_duration_sec, float(w.get("end") or 0.0) - shot_start_sec), 3)
            if we > ws:
                words_out.append({"text": str(w.get("text") or ""), "start": ws, "end": we})
        rel_cues.append(
            {
                "text": str(c.get("text") or ""),
                "start": rel_start,
                "end": rel_end,
                "words": words_out,
            }
        )

    style_id = resolve_subtitle_style_for_paradigm(stage_container, requested_style)
    spec_dict = resolve_subtitle_spec_dict(style_id, workflow_root=workflow_root)
    eff = (requested_effect or "auto").strip().lower()
    final_effect = str(spec_dict.get("effect") or spec_dict.get("animation") or "spring_pop") if (not eff or eff == "auto") else eff
    final_font_size = int(font_size) if (font_size is not None and int(font_size) > 0) else int(spec_dict.get("font_size") or 48)
    return {
        "enabled": bool(rel_cues),
        "style_id": style_id,
        "font_size": max(24, min(96, final_font_size)),
        "effect": final_effect,
        "style_spec": spec_dict,
        "cues": rel_cues,
    }
