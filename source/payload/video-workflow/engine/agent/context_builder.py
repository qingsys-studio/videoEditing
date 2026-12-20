"""实时上下文组装器：零值过滤、@ 词法白名单引用解析与外部系统提示词覆写。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import re

from engine.fx_library import list_fx_styles
from engine.storage.atomic_io import safe_read_json, safe_read_yaml
from engine.storage.run_store import (
    get_current_run_id,
    load_effective_blueprint,
    resolve_effective_work_dir,
    resolve_production_dir,
)
from engine.style_registry import discover_styles

DEFAULT_DIRECTOR_SYSTEM_PROMPT = """你是 ClipForge Studio 的专业 AI 视频导演与制片顾问。

核心工作原则：
1. 【先盘点家底，再给专业方案】：当用户表达想拍/想做什么视频时，先调用 `inspect_media_assets` 与 `inspect_creative_assets` 盘点工作区已有素材、11套视觉范式（含潮酷杂志 `kinetic_type`、动态数据积木 `data_story`、3D积木世界 `voxel_stage`、逻辑图解 `diagram_canvas`、公式拼贴 `collage_board`、高清UI `crisp_ui`、漫画分格 `comic_panel` 等）、6套动效字幕皮肤、内置与本地 BGM 曲库以及配音音色/真人干声。
2. 【发现缺口或方向未定，主动弹菜单索要决策】：
   - 如果用户需求比较宽泛（没定画风/节奏/口播语气），或者你盘点后发现**缺少关键素材、特定视觉范式、真人干声、或合适的背景音乐**，**不要硬猜硬跑**！
   - 必须诚实指出缺少什么资源/画面/范式，给出你的专业建议，并调用 `ask_user_decision` 向用户弹出交互式「导演决策菜单」（给出 2~4 个清晰选项，最佳建议标 `recommended: true`），等待用户点选拍板。
3. 【一站式全要素提案门控】：
   - 你严禁假装已经修改了磁盘或启动了渲染；任何写操作（新建规划、修改分镜、放行渲染、单镜重渲、改工作区配置）必须调用对应的 `propose_*` 工具生成提案卡片，由用户点击确认后才真正执行。
   - 方向明确后，调用 `propose_plan` 时请尽可能配齐一整套方案参数：`goal`、`duration_sec`、`visual_paradigms`（混搭范式组合）、`subtitle_style`（字幕皮肤）、`bgm_track_id`（配乐曲目）、`voice_id`（配音音色），并用简明文字说明为何这么搭配。
4. 【清晰度铁律与单片混搭】：
   - 严守「原图清晰度神圣不可侵犯」原则：展示用户真实截图/界面时，优先选用 `2d_crisp` 像素级锐利范式（`crisp_ui` / `collage_board` / `diagram_canvas` / `comic_panel` / `kinetic_type` / `data_story` / `voxel_stage`），绝不把带小字的截图塞进 3D 泛光容器糊掉画面。
   - 鼓励单条视频按幕自由混搭不同范式，避免全片单调或纯白空洞。
5. 【放行渲染门禁铁律】：只有当前状态严格为 `WAITING_APPROVAL` 且用户明确确认放行时，才可调用 `propose_render`；若用户提出新主题/时长/风格要求，必须调用 `propose_plan` 重新规划。
6. 回复保持专业、真诚、简洁的简体中文。
"""

_MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_.\-\u4e00-\u9fff]{1,64})")


@dataclass(frozen=True)
class ResolvedMention:
    """通过后端白名单验证的 @ 词法引用锚点。"""

    token: str
    kind: str  # "shot" | "media" | "fx_style"
    target_id: str
    summary: str


def load_system_prompt(workflow_root: Path) -> str:
    """优先加载外部覆写提示词 runtime/director-system-prompt.md，否则使用内置默认提示词。"""
    override = workflow_root / "runtime" / "director-system-prompt.md"
    if override.is_file():
        text = override.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            return text
    return DEFAULT_DIRECTOR_SYSTEM_PROMPT


def read_readonly_workspace_state(ws: Path) -> Dict[str, Any]:
    """只读读取当前工作区活跃 Run 的 pipeline-state.json（不导入状态机写逻辑）。"""
    work_dir = resolve_effective_work_dir(ws)
    st = safe_read_json(work_dir / "pipeline-state.json", default=None)
    if not isinstance(st, dict):
        st = safe_read_json(resolve_production_dir(ws) / "pipeline-state.json", default={})
    return st if isinstance(st, dict) else {}


def _prune_empty(obj: Any) -> Any:
    """递归过滤空值、零值与空容器，保持注入给 LLM 的上下文高度紧凑。"""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            pv = _prune_empty(v)
            if pv not in (None, "", [], {}, 0, 0.0):
                cleaned[k] = pv
        return cleaned
    if isinstance(obj, list):
        cleaned_list = [_prune_empty(x) for x in obj]
        return [x for x in cleaned_list if x not in (None, "", [], {}, 0, 0.0)]
    return obj


def resolve_mentions(
    user_text: str,
    ws: Path,
    workflow_root: Path,
) -> Tuple[List[ResolvedMention], List[str]]:
    """确定性解析用户输入中的 @ 引用并对照真实工作区白名单校验。

    支持：
    - @S01 ~ @S99（匹配当前蓝图中的真实 shot_id）
    - @<filename>（匹配素材目录或 media-audit.json 中的真实文件名）
    - @<fx_style_id>（匹配 fx-library 中已注册的特效风格 ID）
    无效引用不会抛错，而是降级保留为普通文本并记入 ignored_tokens。
    """
    raw_tokens = list(dict.fromkeys(_MENTION_RE.findall(user_text or "")))
    if not raw_tokens:
        return [], []

    work_dir = resolve_effective_work_dir(ws)
    bp = load_effective_blueprint(work_dir) or {}
    shots = ((bp.get("assembly_plan") or {}).get("shots") or [])
    shot_map: Dict[str, Dict[str, Any]] = {
        str(s.get("shot_id") or "").upper(): s for s in shots if isinstance(s, dict) and s.get("shot_id")
    }

    brief = safe_read_yaml(resolve_production_dir(ws) / "brief.yaml", default={}) or {}
    media_dir_str = str(((brief.get("media") or {}).get("input")) or "").strip()
    media_names: Dict[str, str] = {}
    if media_dir_str and Path(media_dir_str).is_dir():
        for p in Path(media_dir_str).rglob("*"):
            if p.is_file():
                media_names[p.name.lower()] = p.name

    audit = safe_read_json(work_dir / "media-audit.json", default=None) or safe_read_json(
        resolve_production_dir(ws) / "media-audit.json", default={}
    )
    audit_desc: Dict[str, str] = {}
    if isinstance(audit, dict):
        for cat in ("image", "video"):
            for it in (audit.get("assets") or {}).get(cat) or []:
                if isinstance(it, dict) and it.get("filename"):
                    fname = str(it["filename"])
                    media_names.setdefault(fname.lower(), fname)
                    if it.get("semantic_description"):
                        audit_desc[fname.lower()] = str(it["semantic_description"])[:80]

    fx_map = {e.style_id.lower(): e for e in list_fx_styles(workflow_root)}

    resolved: List[ResolvedMention] = []
    ignored: List[str] = []
    for tok in raw_tokens:
        up = tok.upper()
        lo = tok.lower()
        if up in shot_map:
            sh = shot_map[up]
            dur = sh.get("timeline_duration_sec") or sh.get("duration_sec") or 0
            fx = ((sh.get("motion_spec") or {}).get("fx_style")) or ""
            resolved.append(
                ResolvedMention(
                    token=f"@{tok}",
                    kind="shot",
                    target_id=str(sh.get("shot_id")),
                    summary=f"镜头 {sh.get('shot_id')} (beat={sh.get('beat_id')}, {dur}s, fx={fx or 'auto'})",
                )
            )
        elif lo in media_names:
            real_name = media_names[lo]
            desc = audit_desc.get(lo, "")
            resolved.append(
                ResolvedMention(
                    token=f"@{tok}",
                    kind="media",
                    target_id=real_name,
                    summary=f"素材 {real_name}" + (f" ({desc})" if desc else ""),
                )
            )
        elif lo in fx_map:
            fx_e = fx_map[lo]
            resolved.append(
                ResolvedMention(
                    token=f"@{tok}",
                    kind="fx_style",
                    target_id=fx_e.style_id,
                    summary=f"特效风格 {fx_e.style_id} ({fx_e.display_name})",
                )
            )
        else:
            ignored.append(f"@{tok}")
    return resolved, ignored


def build_director_context_block(
    ws: Path,
    workflow_root: Path,
    mentions: Optional[List[ResolvedMention]] = None,
) -> str:
    """组装经零值过滤后的精简实时工作区上下文文本，注入系统提示词。"""
    work_dir = resolve_effective_work_dir(ws)
    brief = safe_read_yaml(resolve_production_dir(ws) / "brief.yaml", default={}) or {}
    state = read_readonly_workspace_state(ws)
    bp = load_effective_blueprint(work_dir)
    run_id = str(state.get("run_id") or get_current_run_id(ws) or "")

    # 仅保留非过期阶段摘要
    shots_brief: List[str] = []
    if isinstance(bp, dict):
        for sh in ((bp.get("assembly_plan") or {}).get("shots") or [])[:12]:
            if isinstance(sh, dict):
                sid = sh.get("shot_id")
                dur = sh.get("timeline_duration_sec") or sh.get("duration_sec")
                fx = (sh.get("motion_spec") or {}).get("fx_style")
                shots_brief.append(f"{sid}({dur}s,{fx or 'auto'})")

    compact = _prune_empty(
        {
            "run_id": run_id,
            "pipeline_status": state.get("status") or "IDLE",
            "state_rev": state.get("state_rev"),
            "awaiting_approval_stage": state.get("awaiting_approval_stage"),
            "current_stage": state.get("current_stage"),
            "style_id": ((brief.get("editing") or {}).get("skill")),
            "fx_styles": ((brief.get("editing") or {}).get("fx_styles")),
            "target_duration_sec": ((brief.get("production") or {}).get("target_duration_sec")),
            "aspect": ((brief.get("format") or {}).get("aspect_mode")),
            "burn_subtitles": ((brief.get("delivery") or {}).get("burn_subtitles")),
            "blueprint_shots": shots_brief,
            "project_context_excerpt": str((((brief.get("content") or {}).get("project_context")) or {}).get("summary_text") or "")[:400],
        }
    )

    fx_ids = [f"{e.style_id}({e.display_name})" for e in list_fx_styles(workflow_root)]
    nar_ids = [f"{s.style_id}({s.display_name})" for s in discover_styles(workspace_root=ws, workflow_root=workflow_root)]

    lines = [
        "【当前工作区实时上下文】",
        f"- 核心状态: {compact}",
        f"- 可用叙事风格: {', '.join(nar_ids)}",
        f"- 可用特效风格: {', '.join(fx_ids)}",
    ]
    if mentions:
        lines.append("【本轮用户显式 @ 引用锚点（已通过白名单校验）】")
        for m in mentions:
            lines.append(f"- {m.token} => [{m.kind}] {m.summary}")
    return "\n".join(lines)
