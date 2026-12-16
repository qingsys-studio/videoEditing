"""多领域场景特效风格库（FX Style Library）加载、匹配与预设解析器。

支持：
1. 读取 fx-library/registry.yaml 发现全部已注册的领域特效风格包；
2. 加载单个风格包的 fx-skill.md 与 lookdev-preset.json；
3. 在 --fx-style auto 模式下，依据项目背景文本与素材语义关键词自动推荐最契合的特效风格；
4. 在自然语言混搭描述下，输出完整候选目录供 LLM 在规划时按镜混搭 fx_style。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
import json

import yaml


@dataclass(frozen=True)
class FxStyleEntry:
    style_id: str
    display_name: str
    domain_tags: List[str]
    summary: str
    skill_path: Path
    preset_path: Path

    def load_skill_text(self) -> str:
        if not self.skill_path.is_file():
            return ""
        return self.skill_path.read_text(encoding="utf-8", errors="replace").strip()

    def load_preset(self) -> Dict[str, Any]:
        if not self.preset_path.is_file():
            return {}
        data = json.loads(self.preset_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "id": self.style_id,
            "display_name": self.display_name,
            "domain_tags": list(self.domain_tags),
            "summary": self.summary,
        }


def resolve_fx_library_dir(workflow_root: Path) -> Path:
    return workflow_root / "fx-library"


def list_fx_styles(workflow_root: Path) -> List[FxStyleEntry]:
    lib_dir = resolve_fx_library_dir(workflow_root)
    reg_path = lib_dir / "registry.yaml"
    if not reg_path.is_file():
        return []
    raw = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
    entries: List[FxStyleEntry] = []
    for item in (raw.get("styles") or []):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        sid = str(item["id"]).strip()
        entries.append(
            FxStyleEntry(
                style_id=sid,
                display_name=str(item.get("display_name") or sid),
                domain_tags=[str(t).strip().lower() for t in (item.get("domain_tags") or []) if str(t).strip()],
                summary=str(item.get("summary") or "").strip(),
                skill_path=(lib_dir / str(item.get("skill_file") or f"{sid}/fx-skill.md")).resolve(),
                preset_path=(lib_dir / str(item.get("preset_file") or f"{sid}/lookdev-preset.json")).resolve(),
            )
        )
    return entries


def get_fx_style(workflow_root: Path, style_id: str) -> Optional[FxStyleEntry]:
    target = style_id.strip().lower()
    for entry in list_fx_styles(workflow_root):
        if entry.style_id.lower() == target:
            return entry
    return None


def recommend_fx_style(
    workflow_root: Path,
    context_text: str = "",
    requested_fx_style: str = "auto",
) -> Optional[FxStyleEntry]:
    """根据显式风格 ID、自然语言关键词或项目背景文本推荐最契合的特效风格包。"""
    styles = list_fx_styles(workflow_root)
    if not styles:
        return None

    req = (requested_fx_style or "auto").strip()
    if req and req.lower() != "auto":
        exact = get_fx_style(workflow_root, req)
        if exact is not None:
            return exact

    haystack = f"{req} {context_text}".lower()
    keyword_boost: Dict[str, List[str]] = {
        "tech-cyber-telemetry": ["空域", "航迹", "遥测", "gis", "仿真", "卫星", "ai", "saas", "数据", "空间", "云", "telemetry", "spatial", "cyber"],
        "industrial-precision-cad": ["工业", "制造", "cad", "硬件", "机器人", "精密", "芯片", "工程", "蓝图", "机械", "drone", "robotics"],
        "lifestyle-editorial-warm": ["生活", "家居", "咖啡", "人文", "极简", "设计", "美学", "健康", "暖", "editorial", "lifestyle"],
        "kids-playful-papercraft": ["儿童", "教育", "启蒙", "亲子", "绘本", "积木", "手作", "小学", "幼儿园", "kids", "playful"],
        "anime-cel-kinetic": ["二次元", "动漫", "acg", "燃", "星芒", "速度线", "虚拟主播", "番剧", "anime", "cel"],
        "game-hud-voxel-arcade": ["游戏", "体素", "街机", "像素", "元宇宙", "关卡", "电竞", "game", "voxel", "arcade"],
    }

    best_entry = styles[0]
    best_score = -1
    for entry in styles:
        score = 0
        for kw in entry.domain_tags + keyword_boost.get(entry.style_id, []):
            if kw and kw in haystack:
                score += 2
        if score > best_score:
            best_score = score
            best_entry = entry
    return best_entry


def build_fx_library_prompt_block(
    workflow_root: Path,
    requested_fx_style: str = "auto",
    context_text: str = "",
    requested_fx_styles: Optional[List[str]] = None,
) -> str:
    """组装注入 Stage 2 规划器 Prompt 的场景特效风格库指南（支持 Auto 或多选混搭 fx_styles[]）。"""
    styles = list_fx_styles(workflow_root)
    if not styles:
        return ""

    selected_ids: List[str] = []
    if requested_fx_styles:
        selected_ids = [str(x).strip() for x in requested_fx_styles if str(x).strip()]
    elif requested_fx_style and requested_fx_style.strip().lower() != "auto":
        selected_ids = [requested_fx_style.strip()]

    is_auto = (not selected_ids) or (len(selected_ids) == 1 and selected_ids[0].lower() == "auto")
    rec = recommend_fx_style(workflow_root, context_text=context_text, requested_fx_style=selected_ids[0] if selected_ids else "auto")

    lines = [
        "=== 场景特效风格库（FX Style Library）===",
        f"用户指定模式: {'auto (AI 自主推理选型)' if is_auto else '多选/指定混搭 -> ' + ', '.join(selected_ids)}",
    ]
    if is_auto and rec is not None:
        lines.append(f"系统启发式候选参考: {rec.style_id} ({rec.display_name})")

    lines.append("可选特效风格 ID（支持整片统一，也支持在每个镜头 motion_spec.fx_style 中按幕/按镜混搭）：")
    for s in styles:
        preset = s.load_preset()
        when_list = preset.get("when_to_use") or []
        anti_list = preset.get("anti_patterns") or []
        pacing = preset.get("camera_and_pacing") or {}
        when_str = "；".join(str(x) for x in when_list[:2])
        anti_str = "；".join(str(x) for x in anti_list[:1])
        cam_seq = ",".join(str(x) for x in (pacing.get("camera_sequence") or []))
        lines.append(f"- {s.style_id} ({s.display_name}): {s.summary}")
        if when_str:
            lines.append(f"  适用: {when_str}")
        if anti_str:
            lines.append(f"  禁用: {anti_str}")
        if cam_seq:
            lines.append(f"  运镜节奏: avg={pacing.get('avg_shot_duration_sec', 2.8)}s, seq=[{cam_seq}]")

    # 多选模式下将用户勾选的全部 FX Skill 完整导演语法注入 Prompt，指导按幕混搭
    if not is_auto:
        lines.append("\n--- 用户已选定混搭风格的完整导演语法（请优先在这些风格间按幕编排） ---")
        for sid in selected_ids:
            entry = get_fx_style(workflow_root, sid)
            if entry is not None:
                preset = entry.load_preset()
                lines.append(f"#### {entry.style_id} ({entry.display_name})")
                if preset.get("visual_grammar"):
                    lines.append("视觉语法: " + json.dumps(preset["visual_grammar"], ensure_ascii=False))
                if preset.get("shot_recipes"):
                    lines.append("镜头范例: " + json.dumps(preset["shot_recipes"], ensure_ascii=False))
                skill_md = entry.load_skill_text()
                if skill_md:
                    lines.append(skill_md[:900])
    elif rec is not None:
        skill_md = rec.load_skill_text()
        if skill_md:
            lines.append("\n--- 推荐主风格视觉词典 ---")
            lines.append(skill_md[:1500])
    return "\n".join(lines)
