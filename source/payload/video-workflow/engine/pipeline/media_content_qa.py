"""Stage 1 素材全盘内容 QA 理解与 AI 编剧故事线设计器（media_content_qa）：
结合单图识意与自动发现的项目文档（如 media/*.md），先完成「电影编剧级故事弧线（Screenplay Story Arc）」设计，
再确定每份素材的戏剧角色、出场先后顺序与连续镜头衔接方式，写入 media-audit.json 供 Stage 2 导演直接拍片。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import re

from engine.llm_adapter import OpenAICompatibleAdapter, load_llm_config

_ROLE_SLOTS = [
    ("hook", "戏剧开场：抛出痛点冲突或悬念钩子"),
    ("setup", "破局引入：展示核心交互起点与操作入口"),
    ("climax_turn", "视觉高潮：2D 与 3D / 现实与代码发生戏剧性转换"),
    ("proof_detail", "细节实证：多角度/多部件精密验证"),
    ("resolve", "情绪收束：全貌呈现与品牌行动号召"),
]


def _collect_visual_items(media_audit: Dict[str, Any]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    assets = media_audit.get("assets") or {}
    for cat in ("video", "image"):
        for it in assets.get(cat) or []:
            if isinstance(it, dict) and it.get("filename"):
                items.append(
                    {
                        "filename": str(it["filename"]),
                        "category": cat,
                        "width": int(it.get("width") or 0),
                        "height": int(it.get("height") or 0),
                        "aspect_ratio": float(it.get("aspect_ratio") or 1.77),
                        "orientation": str(it.get("orientation") or "unknown"),
                        "semantic_description": str(it.get("semantic_description") or "").strip(),
                    }
                )
    return items


def _heuristic_content_qa(items: List[Dict[str, Any]], goal: str, proj_ctx: str) -> Dict[str, Any]:
    """离线/无 LLM 时的确定性编剧故事线与叙事排序兜底。"""
    warnings: List[str] = []
    for it in items:
        w, h = it["width"], it["height"]
        if w > 0 and h > 0 and max(w, h) < 960:
            warnings.append(f"素材 {it['filename']} 分辨率偏低 ({w}x{h})，采用精致画框构图保护清晰度")

    sequence: List[Dict[str, Any]] = []
    for idx, it in enumerate(items):
        role_id, role_desc = _ROLE_SLOTS[min(idx, len(_ROLE_SLOTS) - 1)]
        if idx == len(items) - 1 and len(items) >= 3:
            role_id, role_desc = _ROLE_SLOTS[-1]
        desc = it["semantic_description"] or f"视觉素材 {it['filename']} ({it['width']}x{it['height']})"
        sequence.append(
            {
                "order": idx + 1,
                "filename": it["filename"],
                "narrative_role": role_id,
                "story_beat": role_desc,
                "pairing_hint": f"第 {idx + 1} 顺位出场（{role_desc}）：{desc[:70]}",
                "continuous_shot_link": "承接上一镜摄影机动势连续推入",
            }
        )

    story_hint = goal.strip() or (proj_ctx.strip()[:140] if proj_ctx.strip() else "基于当前多素材的戏剧冲突短片")
    return {
        "mode": "heuristic",
        "overall_story": story_hint,
        "screenplay_arc": [
            "第一幕（冲突钩子）：打破平面与立体的割裂痛点",
            "第二幕（破局展开）：连续空间俯冲推演核心操作链路",
            "第三幕（解构高潮）：扫描切开表象，展现底层同步机制",
            "第四幕（震撼定格）：立体全貌成型，收束品牌记忆点",
        ],
        "video_logic": "严禁按文件名字母机械平铺，按「痛点悬念 → 操作演进 → 机制拆解 → 全貌收尾」电影叙事推进。",
        "recommended_sequence": sequence,
        "coherence_warnings": warnings,
    }


def _extract_json_obj(raw: Any) -> Optional[Dict[str, Any]]:
    text = raw.content if hasattr(raw, "content") else str(raw or "")
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", cleaned, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def synthesize_media_content_qa(
    *,
    workspace_root: Path,
    workflow_root: Path,
    media_audit: Dict[str, Any],
    brief: Dict[str, Any],
) -> Dict[str, Any]:
    """对全部已审计素材 + 项目文档执行编剧级故事理解与连续镜头排序。"""
    items = _collect_visual_items(media_audit)
    goal = str(((brief.get("content") or {}).get("goal")) or (brief.get("production") or {}).get("description") or "").strip()
    proj_ctx = str(
        media_audit.get("discovered_context_markdown")
        or (((brief.get("content") or {}).get("project_context")) or {}).get("summary_text")
        or ""
    ).strip()
    fallback = _heuristic_content_qa(items, goal, proj_ctx)
    if not items:
        return fallback

    cfg = load_llm_config(workspace_root=workspace_root, workflow_root=workflow_root)
    if not cfg.api_key:
        return fallback

    try:
        adapter = OpenAICompatibleAdapter(cfg)
        prompt_user = (
            "请你作为资深电影编剧与视觉总导演，阅读项目背景与全部素材信息，先设计一条抓人的「四幕故事剧本弧线」，再决定每张素材谁先谁后、各自承担什么戏剧功能、前后镜头如何连续衔接（严禁做成流水账 PPT）。\n"
            "请输出严格 JSON 对象：\n"
            '{"overall_story": "一句话核心戏剧故事线（有冲突、有反转、有画面感）",'
            ' "screenplay_arc": ["第一幕：...", "第二幕：...", "第三幕：...", "第四幕：..."],'
            ' "video_logic": "为什么这样编排节奏与连续空间衔接（2~3句）",'
            ' "recommended_sequence": [{"order": 1, "filename": "真实文件名", "narrative_role": "hook|setup|climax_turn|proof_detail|resolve", "story_beat": "本素材在故事里的具体情节", "pairing_hint": "画面重点与旁白情绪配合建议", "continuous_shot_link": "如何用运镜或匹配剪辑无缝衔接到下一镜"}],'
            ' "coherence_warnings": []}\n\n'
            f"创作目标：{goal or '电影级叙事大片'}\n"
            f"项目信息文档：\n{proj_ctx[:1800] or '无'}\n"
            f"可用素材清单：\n{json.dumps(items[:24], ensure_ascii=False, indent=2)}"
        )
        resp = adapter.chat_completions(
            [
                {"role": "system", "content": "你是电影编剧与视觉叙事专家。只输出合法 JSON 对象，严禁输出多余解释。"},
                {"role": "user", "content": prompt_user},
            ],
            temperature=0.3,
        )
        parsed = _extract_json_obj(resp)
        if parsed and isinstance(parsed.get("recommended_sequence"), list) and parsed["recommended_sequence"]:
            merged_warnings = list(dict.fromkeys([*(fallback["coherence_warnings"]), *(parsed.get("coherence_warnings") or [])]))
            return {
                "mode": "llm_screenplay_qa",
                "overall_story": str(parsed.get("overall_story") or fallback["overall_story"]).strip(),
                "screenplay_arc": list(parsed.get("screenplay_arc") or fallback["screenplay_arc"]),
                "video_logic": str(parsed.get("video_logic") or fallback["video_logic"]).strip(),
                "recommended_sequence": parsed["recommended_sequence"],
                "coherence_warnings": merged_warnings,
            }
    except Exception:  # noqa: BLE001
        pass

    return fallback
