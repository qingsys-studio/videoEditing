"""AI 导演全资源盘点工具与交互式决策菜单工具（纯只读/无状态副作用，严格 <= 220 行）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List
import uuid

from engine.contracts.paradigm_registry import list_visual_paradigms
from engine.contracts.subtitle_styles import list_subtitle_styles
from engine.skills.music_library import list_all_music_tracks
from engine.skills.voice_library import list_local_voice_files
from engine.storage.atomic_io import safe_read_yaml
from engine.storage.run_store import resolve_production_dir

BUILTIN_VOICE_PRESETS: List[Dict[str, str]] = [
    {"voice_id": "zh-CN-YunxiNeural", "name": "云希（活力男声 · 推荐）", "mood": "专业/科技/解说"},
    {"voice_id": "zh-CN-XiaoxiaoNeural", "name": "晓晓（轻快女声 · 推荐）", "mood": "自媒体/种草/潮酷"},
    {"voice_id": "zh-CN-YunjianNeural", "name": "云健（沉稳播音男声）", "mood": "发布会/纪录/商业"},
    {"voice_id": "zh-CN-XiaoyiNeural", "name": "晓伊（元气二次元女声）", "mood": "二次元/趣味/漫画"},
    {"voice_id": "zh-CN-YunyangNeural", "name": "云扬（新闻科普男声）", "mood": "深度科普/逻辑图解"},
]


def get_creative_tool_schemas() -> List[Dict[str, Any]]:
    """返回全资源盘点与交互决策菜单的 OpenAI Function Calling schemas。"""
    return [
        {
            "type": "function",
            "function": {
                "name": "inspect_creative_assets",
                "description": (
                    "只读盘点当前引擎与工作区掌握的全部创作资源：11套视觉表达范式、6套动效字幕皮肤、"
                    "内置与本地目录的 BGM 曲库（含 BPM/情绪）、内置免费神经配音与本地真人干声/配音库。"
                    "当用户表达拍摄想法、或需要评估是否缺少资源/推荐完整创作方案前，应主动调用此工具。"
                ),
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "ask_user_decision",
                "description": (
                    "向用户弹出交互式「导演决策菜单卡片」索要明确选择（纯交互，不修改任何磁盘状态）。"
                    "适用场景：1) 用户的拍摄方向较宽泛，提供 2~4 套风格/混搭方向供选择；"
                    "2) 盘点后发现缺少素材、特定视觉范式、真人干声或理想配乐，诚实告知缺口并给出替代/补充选项让用户拍板。"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "决策卡片标题，如「请选择本次短片的创意方向」或「检测到素材/资源缺口，请确认处理方式」"},
                        "gap_notice": {"type": "string", "description": "可选：明确指出当前缺少哪些素材、范式、配乐或配音资源，以及对应建议"},
                        "multi_select": {"type": "boolean", "description": "是否允许多选，默认 false（单选）"},
                        "allow_custom": {"type": "boolean", "description": "是否显示自定义补充输入框，默认 true"},
                        "options": {
                            "type": "array",
                            "description": "提供给用户的 2~5 个可执行选项，推荐项设 recommended=true 并排在首位",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "string", "description": "选项唯一 ID，如 opt_a"},
                                    "label": {"type": "string", "description": "简短醒目的选项标题（6~18字）"},
                                    "description": {"type": "string", "description": "该选项的具体视觉范式、配乐、配音与预期效果说明"},
                                    "badge": {"type": "string", "description": "可选短标签，如「推荐」「潮酷风」「先补素材」"},
                                    "recommended": {"type": "boolean", "description": "是否为 AI 推荐选项"},
                                },
                                "required": ["label"],
                            },
                        },
                    },
                    "required": ["title", "options"],
                },
            },
        },
    ]


def execute_inspect_creative_assets(ws: Path, workflow_root: Path) -> Dict[str, Any]:
    """聚合全部可用视觉范式、动效字幕、曲库与配音资源，并检测工作区基本资源缺口。"""
    paradigms = [
        {
            "id": p.get("paradigm_id"),
            "name": p.get("display_name"),
            "pipeline": p.get("render_pipeline"),
            "best_for": p.get("best_for"),
        }
        for p in list_visual_paradigms()
    ]
    subtitles = [
        {
            "id": s.get("style_id"),
            "name": s.get("display_name"),
            "summary": s.get("summary"),
        }
        for s in list_subtitle_styles()
    ]
    tracks = [
        {
            "track_id": t.get("track_id"),
            "title": t.get("title"),
            "mood": t.get("mood"),
            "bpm": t.get("bpm"),
            "source": t.get("source"),
        }
        for t in list_all_music_tracks(workflow_root, workspace_root=ws)[:20]
    ]
    local_voices = [
        {
            "name": v.get("name"),
            "source": v.get("source"),
            "path": v.get("path"),
        }
        for v in list_local_voice_files(workflow_root, workspace_root=ws)[:15]
    ]

    brief = safe_read_yaml(resolve_production_dir(ws) / "brief.yaml", default={}) or {}
    media_dir_str = str(((brief.get("media") or {}).get("input")) or "").strip()
    media_files: List[str] = []
    if media_dir_str and Path(media_dir_str).is_dir():
        exts = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".mkv"}
        media_files = [p.name for p in Path(media_dir_str).rglob("*") if p.is_file() and p.suffix.lower() in exts]

    context_text = str(((brief.get("production") or {}).get("project_context")) or "").strip()
    gaps: List[str] = []
    if not media_files:
        gaps.append("工作区尚未放入任何图片或视频素材（可先补充素材，或用纯动态图文/数据/积木范式先行制作）")
    elif len(media_files) < 3:
        gaps.append(f"当前仅有 {len(media_files)} 个画面素材，若做多幕节奏短片建议补充素材或搭配数据/逻辑图解范式撑起画面密度")
    if not context_text:
        gaps.append("未提供项目/产品背景文档（如产品卖点或脚本要点），AI 将依赖你的对话口述来提炼文案")

    from engine.skills.three_vault import list_vault_items
    three_vault = [
        {"item_id": v.get("item_id"), "title": v.get("title"), "kind": v.get("kind"), "techniques": v.get("techniques")}
        for v in list_vault_items(workflow_root)[:12]
    ]

    return {
        "visual_paradigms": paradigms,
        "subtitle_styles": subtitles,
        "music_tracks": tracks,
        "voice_presets": BUILTIN_VOICE_PRESETS,
        "local_voice_files": local_voices,
        "three_vault_references": three_vault,
        "workspace_media_count": len(media_files),
        "has_project_context": bool(context_text),
        "detected_gaps": gaps,
    }


def execute_ask_user_decision(args: Dict[str, Any]) -> Dict[str, Any]:
    """校验并构建标准化的导演交互决策菜单对象。"""
    title = str(args.get("title") or "请确认你的创作偏好").strip()
    gap_notice = str(args.get("gap_notice") or "").strip()
    multi_select = bool(args.get("multi_select", False))
    allow_custom = bool(args.get("allow_custom", True))
    raw_opts = args.get("options") if isinstance(args.get("options"), list) else []

    options: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_opts[:6]):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        options.append(
            {
                "id": str(item.get("id") or f"opt_{idx + 1}").strip(),
                "label": label,
                "description": str(item.get("description") or "").strip(),
                "badge": str(item.get("badge") or ("推荐" if item.get("recommended") else "")).strip(),
                "recommended": bool(item.get("recommended", False)),
            }
        )

    if len(options) < 2:
        return {"ok": False, "error": "ask_user_decision 至少需要 2 个有效选项"}

    menu = {
        "decision_id": f"dec-{uuid.uuid4().hex[:10]}",
        "title": title,
        "gap_notice": gap_notice,
        "multi_select": multi_select,
        "allow_custom": allow_custom,
        "options": options,
        "status": "PENDING",
    }
    return {"ok": True, "menu": menu}
