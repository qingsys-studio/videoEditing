"""AI 导演白名单 Function Calling 工具集（仅含只读查询工具与结构化提案生成工具，零状态副作用）。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.agent.context_builder import read_readonly_workspace_state
from engine.agent.creative_tools import (
    execute_ask_user_decision,
    execute_inspect_creative_assets,
    get_creative_tool_schemas,
)
from engine.agent.proposal_store import create_proposal
from engine.contracts.run_models import STATUS_WAITING_APPROVAL
from engine.fx_library import list_fx_styles
from engine.storage.atomic_io import safe_read_json, safe_read_yaml
from engine.storage.run_store import (
    get_current_run_id,
    load_effective_blueprint,
    resolve_effective_work_dir,
    resolve_production_dir,
)
from engine.style_registry import discover_styles

READONLY_TOOLS = {
    "inspect_media_assets",
    "inspect_current_blueprint",
    "list_available_styles",
    "inspect_creative_assets",
    "ask_user_decision",
}
PROPOSAL_TOOLS = {
    "propose_plan",
    "propose_shot_patch",
    "propose_render",
    "propose_rerender_shot",
    "propose_workspace_settings",
}


@dataclass
class ToolExecResult:
    """单个工具执行返回给模型的结构化结果（若为提案或决策菜单工具则附带对应结构）。"""

    tool_name: str
    ok: bool
    output: Dict[str, Any]
    proposal: Optional[Dict[str, Any]] = None
    decision_menu: Optional[Dict[str, Any]] = None


def get_director_tool_schemas() -> List[Dict[str, Any]]:
    """返回标准 OpenAI Function Calling tools schema 列表。"""
    return [
        {
            "type": "function",
            "function": {
                "name": "inspect_media_assets",
                "description": "只读查询当前工作区素材目录中的图片/视频文件名、分辨率、横竖屏方向与视觉识意描述。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "inspect_current_blueprint",
                "description": "只读查询当前生效的分镜蓝图（包含所有分幕 beats 口播文案与镜头 shots 参数）。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_available_styles",
                "description": "只读列出所有可用的 L2 叙事剪辑风格与 FX 场景特效风格包及其简介。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_plan",
                "description": "生成「规划新视频方案」提案卡片（需用户点击确认后才创建新 Run 并生成分镜，不会直接修改磁盘）。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "goal": {"type": "string", "description": "本次视频的核心主题、卖点或导演要求"},
                        "duration_sec": {"type": "number", "description": "目标成片时长（秒），如 20"},
                        "aspect": {"type": "string", "enum": ["auto", "16:9", "9:16"], "description": "目标画幅"},
                        "style_id": {"type": "string", "description": "L2 叙事风格 ID"},
                        "fx_styles": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "场景特效风格 ID 数组（可多选混搭或 ['auto']）",
                        },
                        "visual_paradigms": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "推荐混搭的视觉范式 ID 列表，如 ['kinetic_type', 'data_story', 'voxel_stage', 'comic_panel']",
                        },
                        "subtitle_style": {
                            "type": "string",
                            "description": "推荐的动效字幕皮肤 ID，如 'auto'、'neon_pop'、'clean_editorial'、'bold_block'",
                        },
                        "bgm_track_id": {
                            "type": "string",
                            "description": "推荐的 BGM 曲目 ID（来自 inspect_creative_assets）",
                        },
                        "voice_id": {
                            "type": "string",
                            "description": "推荐的配音音色 ID，如 'zh-CN-YunxiNeural'、'zh-CN-XiaoxiaoNeural'",
                        },
                        "summary": {"type": "string", "description": "展示给用户的简洁提案摘要（涵盖画面范式、字幕、配音与配乐）"},
                    },
                    "required": ["goal"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_shot_patch",
                "description": "生成「修改分镜镜头/口播」提案卡片（需用户确认后才通过 CommandBus 校验落盘并使下游失效）。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "shot_edits": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "shot_id": {"type": "string", "description": "目标镜头 ID，如 S02"},
                                    "shot_index": {"type": "integer", "description": "1-based 镜头序号（无 shot_id 时可用）"},
                                    "duration_sec": {"type": "number", "description": "新时长（秒）"},
                                    "fx_style": {"type": "string", "description": "新场景特效风格 ID"},
                                    "narration_text": {"type": "string", "description": "该镜所属分幕的新口播文案"},
                                },
                            },
                        },
                        "summary": {"type": "string", "description": "展示给用户的简洁修改说明"},
                    },
                    "required": ["shot_edits"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_render",
                "description": "生成「放行分镜并开始渲染成片」提案卡片（仅当当前状态为 WAITING_APPROVAL 时允许调用）。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "note": {"type": "string", "description": "审批放行备注"},
                        "summary": {"type": "string", "description": "展示给用户的渲染说明"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_rerender_shot",
                "description": "生成「单镜重渲并快速重封装」提案卡片。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "shot_id": {"type": "string", "description": "需重渲的镜头 ID，如 S02"},
                        "reason": {"type": "string", "description": "重渲原因说明"},
                    },
                    "required": ["shot_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_workspace_settings",
                "description": "生成「调整工作区配置（画幅/字幕烧录/风格）」提案卡片（不立即规划或渲染）。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "aspect": {"type": "string", "enum": ["auto", "16:9", "9:16"]},
                        "burn_subtitles": {"type": "boolean"},
                        "style_id": {"type": "string"},
                        "fx_styles": {"type": "array", "items": {"type": "string"}},
                        "subtitle_style": {"type": "string"},
                        "bgm_track_id": {"type": "string"},
                        "voice_id": {"type": "string"},
                        "duration_sec": {"type": "number"},
                        "summary": {"type": "string"},
                    },
                },
            },
        },
        *get_creative_tool_schemas(),
    ]


def execute_director_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    *,
    ws: Path,
    workflow_root: Path,
) -> ToolExecResult:
    """确定性执行白名单工具（严格只读或只写 proposal_store，绝不触碰 brief/blueprint/pipeline-state）。"""
    args = arguments if isinstance(arguments, dict) else {}
    work_dir = resolve_effective_work_dir(ws)

    if tool_name == "inspect_media_assets":
        audit = safe_read_json(work_dir / "media-audit.json", default=None) or safe_read_json(
            resolve_production_dir(ws) / "media-audit.json", default={}
        )
        assets: List[Dict[str, Any]] = []
        if isinstance(audit, dict):
            for cat in ("image", "video"):
                for it in (audit.get("assets") or {}).get(cat) or []:
                    if isinstance(it, dict):
                        assets.append(
                            {
                                "filename": it.get("filename"),
                                "category": cat,
                                "width": it.get("width"),
                                "height": it.get("height"),
                                "orientation": it.get("orientation"),
                                "description": it.get("semantic_description") or "",
                            }
                        )
        content_qa = audit.get("content_qa") if isinstance(audit, dict) else None
        return ToolExecResult(
            tool_name,
            True,
            {"count": len(assets), "assets": assets[:30], "content_qa": content_qa},
        )

    if tool_name == "inspect_current_blueprint":
        bp = load_effective_blueprint(work_dir)
        if not isinstance(bp, dict):
            return ToolExecResult(tool_name, True, {"exists": False, "message": "当前工作区尚未生成分镜蓝图"})
        return ToolExecResult(
            tool_name,
            True,
            {
                "exists": True,
                "style_reasoning": bp.get("style_reasoning", ""),
                "beats": bp.get("beats") or [],
                "shots": ((bp.get("assembly_plan") or {}).get("shots") or []),
            },
        )

    if tool_name == "list_available_styles":
        nar = [{"style_id": s.style_id, "display_name": s.display_name} for s in discover_styles(workspace_root=ws, workflow_root=workflow_root)]
        fx = [{"id": e.style_id, "display_name": e.display_name, "summary": e.summary} for e in list_fx_styles(workflow_root)]
        return ToolExecResult(tool_name, True, {"narrative_styles": nar, "fx_styles": fx})

    if tool_name == "inspect_creative_assets":
        return ToolExecResult(tool_name, True, execute_inspect_creative_assets(ws, workflow_root))

    if tool_name == "ask_user_decision":
        dec_res = execute_ask_user_decision(args)
        if not dec_res.get("ok"):
            return ToolExecResult(tool_name, False, {"error": dec_res.get("error", "决策菜单参数无效")})
        menu = dec_res["menu"]
        return ToolExecResult(
            tool_name,
            True,
            {"decision_menu_presented": True, "decision_id": menu["decision_id"], "option_count": len(menu["options"])},
            decision_menu=menu,
        )

    # --- 提案生成工具（绑定当前 run_id 与 state_rev） ---
    state = read_readonly_workspace_state(ws)
    cur_status = str(state.get("status") or "IDLE")
    cur_run_id = str(state.get("run_id") or get_current_run_id(ws) or "")
    cur_rev = int(state.get("state_rev") or 0)

    if tool_name == "propose_render":
        if cur_status != STATUS_WAITING_APPROVAL:
            return ToolExecResult(
                tool_name,
                False,
                {
                    "rejected": True,
                    "reason": (
                        f"当前流水线状态为 {cur_status}（并非 {STATUS_WAITING_APPROVAL}），"
                        "禁止跳过分镜审批直接放行渲染。请先调用 `propose_plan` 生成新方案。"
                    ),
                },
            )
        summary = str(args.get("summary") or "确认当前分镜蓝图并启动 Stage 2.5 → Stage 10 全链路配音与渲染").strip()
        prop = create_proposal(
            ws,
            tool_name=tool_name,
            title="放行分镜并开始渲染成片",
            summary=summary,
            params={"note": str(args.get("note") or "Confirmed via Director Proposal")},
            bound_run_id=cur_run_id,
            bound_state_rev=cur_rev,
        )
        return ToolExecResult(tool_name, True, {"proposal_created": True, "proposal_id": prop["proposal_id"]}, proposal=prop)

    if tool_name == "propose_plan":
        goal = str(args.get("goal") or "").strip()
        if not goal:
            return ToolExecResult(tool_name, False, {"error": "propose_plan 缺少必填参数 goal"})
        fx_list = args.get("fx_styles") if isinstance(args.get("fx_styles"), list) else []
        vp_list = args.get("visual_paradigms") if isinstance(args.get("visual_paradigms"), list) else []
        params = {
            "goal": goal,
            "duration_sec": float(args["duration_sec"]) if args.get("duration_sec") else None,
            "aspect": str(args.get("aspect") or "").strip() or None,
            "style_id": str(args.get("style_id") or "").strip() or None,
            "fx_styles": [str(x).strip() for x in fx_list if str(x).strip()] or None,
            "visual_paradigms": [str(x).strip() for x in vp_list if str(x).strip()] or None,
            "subtitle_style": str(args.get("subtitle_style") or "").strip() or None,
            "bgm_track_id": str(args.get("bgm_track_id") or "").strip() or None,
            "voice_id": str(args.get("voice_id") or "").strip() or None,
        }
        clean_params = {k: v for k, v in params.items() if v is not None}
        dur_hint = f" · {clean_params['duration_sec']}s" if "duration_sec" in clean_params else ""
        vp_hint = f" · 范式 {', '.join(clean_params['visual_paradigms'])}" if "visual_paradigms" in clean_params else ""
        summary = str(args.get("summary") or f"新建隔离 Run 并规划全要素分镜：{goal[:60]}{dur_hint}{vp_hint}").strip()
        prop = create_proposal(
            ws,
            tool_name=tool_name,
            title="新建视频分镜规划方案",
            summary=summary,
            params=clean_params,
            bound_run_id=cur_run_id,
            bound_state_rev=cur_rev,
        )
        return ToolExecResult(tool_name, True, {"proposal_created": True, "proposal_id": prop["proposal_id"]}, proposal=prop)

    if tool_name == "propose_shot_patch":
        edits = args.get("shot_edits") if isinstance(args.get("shot_edits"), list) else []
        if not edits:
            return ToolExecResult(tool_name, False, {"error": "propose_shot_patch 缺少有效的 shot_edits 列表"})
        if load_effective_blueprint(work_dir) is None:
            return ToolExecResult(tool_name, False, {"error": "当前工作区尚未生成分镜蓝图，请先使用 propose_plan"})
        summary = str(args.get("summary") or f"调整 {len(edits)} 处分镜参数并自动使下游阶段失效").strip()
        prop = create_proposal(
            ws,
            tool_name=tool_name,
            title="修改分镜蓝图参数",
            summary=summary,
            params={"shot_edits": edits},
            bound_run_id=cur_run_id,
            bound_state_rev=cur_rev,
        )
        return ToolExecResult(tool_name, True, {"proposal_created": True, "proposal_id": prop["proposal_id"]}, proposal=prop)

    if tool_name == "propose_rerender_shot":
        shot_id = str(args.get("shot_id") or "").strip()
        if not shot_id:
            return ToolExecResult(tool_name, False, {"error": "propose_rerender_shot 缺少 shot_id"})
        summary = str(args.get("reason") or f"清除镜头 {shot_id} 缓存并局部重渲重封装").strip()
        prop = create_proposal(
            ws,
            tool_name=tool_name,
            title=f"单镜重渲：{shot_id}",
            summary=summary,
            params={"shot_id": shot_id},
            bound_run_id=cur_run_id,
            bound_state_rev=cur_rev,
        )
        return ToolExecResult(tool_name, True, {"proposal_created": True, "proposal_id": prop["proposal_id"]}, proposal=prop)

    if tool_name == "propose_workspace_settings":
        allowed_keys = ("aspect", "burn_subtitles", "style_id", "fx_styles", "duration_sec", "subtitle_style", "bgm_track_id", "voice_id")
        clean_params = {k: args[k] for k in allowed_keys if k in args and args[k] is not None}
        if not clean_params:
            return ToolExecResult(tool_name, False, {"error": "未指定任何可修改的工作区配置字段"})
        summary = str(args.get("summary") or f"更新工作区配置：{', '.join(clean_params.keys())}").strip()
        prop = create_proposal(
            ws,
            tool_name=tool_name,
            title="更新工作区创作配置",
            summary=summary,
            params=clean_params,
            bound_run_id=cur_run_id,
            bound_state_rev=cur_rev,
        )
        return ToolExecResult(tool_name, True, {"proposal_created": True, "proposal_id": prop["proposal_id"]}, proposal=prop)

    return ToolExecResult(tool_name, False, {"error": f"未在白名单中的工具: {tool_name}"})
