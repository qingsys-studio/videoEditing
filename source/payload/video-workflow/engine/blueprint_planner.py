"""Stage 2 分镜蓝图规划器（上下文聚合、Prompt 装配与规划落盘）。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import json

import yaml

from engine.contracts.blueprint_validator import (
    ALLOWED_SHOT_KINDS,
    KINETIC_MOTION_REQUIRED_FIELDS,
    _extract_shot_duration,
    _is_kinetic_metaphor_style,
    collect_valid_media_refs,
    collect_visual_media_filenames,
    normalize_blueprint,
    parse_blueprint_response,
    validate_edit_blueprint,
)
from engine.cinema.direction_compiler import compile_blueprint_cinema_directives
from engine.contracts.cinema_grammar import CINEMA_STYLE_ID
from engine.contracts.paradigm_registry import build_paradigm_prompt_block
from engine.fx_library import build_fx_library_prompt_block
from engine.llm_adapter import (
    DEFAULT_MAX_RETRIES,
    LLMGenerationResult,
    MockResponseProvider,
    OpenAICompatibleAdapter,
    load_llm_config,
)
from engine.storage.run_store import resolve_effective_work_dir, resolve_production_dir, save_approved_blueprint
from engine.style_registry import StyleDescriptor, resolve_style


STYLE_REF_FILES = (
    "01-directing.md",
    "02-visual-language.md",
    "03-editing-rhythm.md",
    "04-typography-graphics.md",
    "05-sound-music.md",
)


@dataclass
class BlueprintPlanResult:
    """Stage 2 分镜规划器输出结果。"""

    blueprint_path: Path
    blueprint: Dict[str, Any]
    model: str
    attempts: int
    retries: int
    used_mock: bool


def _read_text_optional(path: Path, max_chars: Optional[int] = None) -> str:
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if max_chars is not None and len(text) > max_chars:
        return text[:max_chars] + "\n... (truncated)"
    return text


def _load_yaml_required(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"缺少必需文件: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"YAML 内容不是字典对象: {path}")
    return data


def _load_json_required(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"缺少必需文件: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"JSON 内容不是对象: {path}")
    return data


def assemble_planner_context(
    workspace_root: Path,
    workflow_root: Path,
) -> Dict[str, Any]:
    """聚合 Stage 2 规划所需的全部业务输入与 L2 风格约束。"""
    work_dir = resolve_effective_work_dir(workspace_root)
    production_dir = resolve_production_dir(workspace_root)
    brief_file = (work_dir / "brief.snapshot.yaml") if (work_dir / "brief.snapshot.yaml").is_file() else (production_dir / "brief.yaml")
    brief = _load_yaml_required(brief_file)
    audit_file = (work_dir / "media-audit.json") if (work_dir / "media-audit.json").is_file() else (production_dir / "media-audit.json")
    media_audit = _load_json_required(audit_file)

    style_id = str((brief.get("editing") or {}).get("skill") or "").strip()
    style_desc: StyleDescriptor = resolve_style(
        style_id=style_id,
        workspace_root=workspace_root,
        workflow_root=workflow_root,
    )

    style_bundle: Dict[str, str] = {
        "SKILL.md": _read_text_optional(style_desc.skill_md_path, max_chars=4000),
        "style-profile.yaml": _read_text_optional(style_desc.style_profile_path, max_chars=2500),
        "capability-policy.yaml": _read_text_optional(style_desc.capability_policy_path, max_chars=4000),
    }
    for ref_name in STYLE_REF_FILES:
        ref_path = style_desc.references_dir / ref_name
        content = _read_text_optional(ref_path, max_chars=4500)
        if content:
            style_bundle[f"references/{ref_name}"] = content

    asr_path = production_dir / "asr-timing-evidence.json"
    asr_evidence = None
    if asr_path.is_file():
        try:
            asr_evidence = json.loads(asr_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            asr_evidence = None

    script_text = ""
    script_path_str = str(((brief.get("assets") or {}).get("script") or {}).get("path") or "").strip()
    if script_path_str:
        script_text = _read_text_optional(Path(script_path_str), max_chars=6000)

    editing_cfg = brief.get("editing") or {}
    fx_style_req = str(editing_cfg.get("fx_style") or "auto")
    raw_fx_list = editing_cfg.get("fx_styles")
    fx_styles_list = [str(x).strip() for x in raw_fx_list if str(x).strip()] if isinstance(raw_fx_list, list) else None
    proj_ctx_text = str(((brief.get("content") or {}).get("project_context") or {}).get("summary_text") or "")
    goal_text = str((brief.get("production") or {}).get("description") or "")
    fx_prompt_block = build_fx_library_prompt_block(
        workflow_root=workflow_root,
        requested_fx_style=fx_style_req,
        requested_fx_styles=fx_styles_list,
        context_text=f"{goal_text}\n{proj_ctx_text}",
    )

    return {
        "brief": brief,
        "media_audit": media_audit,
        "style_descriptor": style_desc,
        "style_bundle": style_bundle,
        "asr_evidence": asr_evidence,
        "script_text": script_text,
        "fx_prompt_block": fx_prompt_block,
    }


def build_planner_messages(context: Dict[str, Any]) -> List[Dict[str, str]]:
    """根据已装配的上下文构造 OpenAI 兼容 system / user 消息列表。"""
    brief = context["brief"]
    media_audit = context["media_audit"]
    style_bundle = context["style_bundle"]
    script_text = context["script_text"]
    asr_evidence = context["asr_evidence"]

    all_valid_assets = sorted(
        {
            item.get("filename")
            for cat_items in (media_audit.get("assets") or {}).values()
            if isinstance(cat_items, list)
            for item in cat_items
            if isinstance(item, dict) and item.get("filename")
        }
    )

    style_desc = context.get("style_descriptor")
    style_profile = style_desc.profile if style_desc is not None else None
    active_style_id = str((brief.get("editing") or {}).get("skill") or "").strip().lower()
    is_cinema = active_style_id == CINEMA_STYLE_ID
    is_kinetic = is_cinema or _is_kinetic_metaphor_style({}, brief, style_profile=style_profile)
    cinema_rule = (
        "8. 【电影工业导演流程（cinema-director-vibe 专属硬约束）】\n"
        "   - 必须在顶层输出 `director_treatment` 对象，包含：`logline`、`visual_motif`、`emotion_curve`（4段数组）、`color_script`、`anti_ppt_rules` 与 `asset_gap_notes`。\n"
        "   - 编剧叙事与快慢节奏铁律：严禁按文件名机械平铺，必须遵循 Stage 1 编剧故事弧线（痛点起点 -> 交互过程 -> 2D/3D 转变高潮 -> 完整场景定格）。20~24 秒成片必须编排 **8~9 个快慢交错的 motion_graphic 镜头**（包含 1.2s~1.6s 的快切卡点特写连击段 + 4.0s~4.8s 的 `infinite_canvas` 连续俯冲段 + 2.8s~3.2s 的 `split_scan_ar` 扫描解构段），严禁 5 镜平均 4 秒的温吞节奏。\n"
        "   - 分幕多花样字幕编排：在 `beats[]` 中为不同情绪分幕显式配置不同的 `subtitle_style`（全片至少混搭 3~4 套不同内置字幕花样，如开场/收尾用 `gold_luxury_serif`、无限画布用 `paper_minimal` 或 `glass_pill`、代码扫描用 `typewriter_terminal`、快切高潮用 `neon_cyber_glow` 或 `kinetic_karaoke`）。\n"
        "   - 每个镜头必须输出 `cinema_grammar` 对象（shot_size, camera_move, cut_logic, rack_focus, foreground_prop, director_intent）。全片至少包含 1 个 `infinite_canvas`（提供中文业务 `props.callouts[{label, detail}]`）和 1 个 `split_scan_ar`（提供贴合业务的 `props.code_lines[]` 与 `props.depth_tags[]`）；开场可设 `render_mode: vibe_motion` 编写 2D->3D 空间折叠原创场景，收尾 `studio_pbr_showcase` 传入核心全景图作 3D 影棚立体展台收束。\n"
        if is_cinema
        else ""
    )
    kinetic_rule = (
        "7. 当前风格启用高动效/隐喻策略：\n"
        "   - 每个 motion_graphic 镜头的 motion_spec 必须包含 template_id, visual_metaphor, stage_container, camera_rig, lookdev_preset, props，并推荐提供 sfx_cues[]。\n"
        "   - 视觉隐喻与双轨创意策略：visual_metaphor 必须写出具体的物理/空间叙事动作（如‘散乱晶体磁吸咬合’而非‘科技感背景’）。全片建议挑选 1~2 个纯 3D 抽象隐喻/开场/高潮镜头设置 `motion_spec.render_mode: vibe_motion`（触发 AI 现场融合 3D 灵感仓库与 @studio3d 高级画笔库编写独一无二的原创 3D 代码），其余展示产品截图或信息图解的镜头使用 2D 锐利范式（crisp_ui / diagram_canvas / collage_board / ui_popout_25d）或商业棚拍 `studio_pbr_showcase` 保证清晰度与稳定性。\n"
        "   - 每个 beat 必须提供广告级短句口播旁白 `narration_text`（强动词、无废话、节奏鲜明）与分幕视觉主题 `color_theme`（在 amber_tension / emerald_telemetry / obsidian_neon_dark / solar_gold_climax 间做色彩变奏，避免全片单调同色）。\n"
        "   - 必须 100% 覆盖输入清单中的所有有效图片和视频素材；多张关联截图可通过 `stage_container: multi_screen_cascade` 与 `props.screenshot_assets: [...]` 组合展示。\n"
        if is_kinetic
        else ""
    )

    system_prompt = (
        "你是 Video Editing Workflow 的 Stage 2 导演与分镜规划器（Edit Blueprint Planner）。\n"
        "你的职责是严格遵循 Production Brief 与 L2 风格策略，生成符合 templates/edit-blueprint.yaml 契约的 YAML。\n"
        "铁律：\n"
        "1. 仅输出合法 YAML（不要输出多余解释）。\n"
        "2. 禁止出现任何 MCP 方法名、DaVinci Resolve API 或底层脚本名。\n"
        "3. 必须包含顶层字段：version, production_id, style(含 skill), beats(非空), capability_requirements, assembly_plan(含非空 shots)。\n"
        "4. 每个 shot 必须有唯一的 shot_id、正数 timeline_duration_sec（>0），且 beat_id 必须引用 beats[] 中已定义的 beat_id。\n"
        "5. 当 shot_kind 为 footage（默认）时，source_asset 必须严格取自给定素材白名单，严禁编造不存在的文件名。\n"
        "6. 当 shot_kind 为 motion_graphic 时，必须提供非空的 motion_spec 字典字段（如 template_id, props 等）。\n"
        + kinetic_rule
        + cinema_rule
    )

    detailed_visuals = []
    assets_map = media_audit.get("assets") or {}
    for cat in ("video", "image"):
        for item in (assets_map.get(cat) or []):
            if isinstance(item, dict):
                entry = {"type": cat, "filename": item.get("filename"), "relative_path": item.get("relative_path")}
                if item.get("semantic_description"):
                    entry["semantic_description"] = item["semantic_description"]
                if isinstance(item.get("visual_analysis"), dict):
                    entry["visual_analysis"] = item["visual_analysis"]
                detailed_visuals.append(entry)

    media_section_text = (
        "## 2. 真实素材审计清单（必须 100% 覆盖全部有效 video/image 素材，严禁编造文件名）\n"
        + f"- 可用画面素材（含多模态/人工识意）:\n```json\n{json.dumps(detailed_visuals, ensure_ascii=False, indent=2)}\n```\n"
        + f"- 全部已审计文件名: {json.dumps(all_valid_assets, ensure_ascii=False)}\n"
        if detailed_visuals
        else (
            "## 2. 零素材纯想法创作模式（Pure Procedural Vibe-Motion）\n"
            "- 当前工作区未提供图片或视频素材（`video=0, image=0`），所有镜头均应设为 `shot_kind: motion_graphic`。\n"
            "- 请充分发挥程序化 3D 与动态图形创造力，在 6~8 个快慢交错镜头间自由混搭以下高审美程序化舞台：\n"
            "  1. `voxel_scene_builder_3d`（3D 体素积木生长引擎：`props.blueprint_preset` 可选 `voxel_cat_desk` 积木橘猫敲键盘工位、`city_block_rise` 微缩建筑群拔地生长、`expo_booth_assembly` 立体展台搭建）；\n"
            "  2. `great_circle_globe_3d`（极简黑金 3D 地球大圆航线：可定制 `kicker`, `metric`, `unit`, `origin`, `destination`, `region_en`, `region_zh`）；\n"
            "  3. `diagram_canvas`（逻辑推演节点连线）、`split_scan_ar`（极简代码透视）、`kinetic_type`（克制动力学大字）、`blackhole_cinema` / `snow_godrays_3d`。\n"
            "- 严禁编造任何 `screenshot_asset` 或 `source_asset` 文件名，同片同一舞台最多出现 2 次！\n"
        )
    )
    user_sections: List[str] = [
        "## 1. Production Brief\n```yaml\n" + yaml.safe_dump(brief, allow_unicode=True, sort_keys=False) + "```",
        media_section_text,
    ]

    proj_ctx = ((brief.get("content") or {}).get("project_context") or {}).get("summary_text")
    if isinstance(proj_ctx, str) and proj_ctx.strip():
        user_sections.append(f"## 2.5 项目背景文档（--context 注入）\n{proj_ctx.strip()}")
    content_qa = media_audit.get("content_qa")
    if isinstance(content_qa, dict) and content_qa.get("recommended_sequence"):
        user_sections.append(
            "## 2.6 素材全盘内容 QA 理解与推荐叙事先后顺序（请优先遵循整体逻辑与素材搭配顺序）\n"
            f"```json\n{json.dumps(content_qa, ensure_ascii=False, indent=2)[:4000]}\n```"
        )
    if script_text:
        user_sections.append(f"## 3. 冻结文稿 / 旁白脚本\n```text\n{script_text}\n```")
    if asr_evidence is not None:
        user_sections.append(f"## 4. 旁白时间戳证据（asr-timing-evidence.json）\n```json\n{json.dumps(asr_evidence, ensure_ascii=False)[:3000]}\n```")

    style_parts = [f"### {rel_name}\n{content}" for rel_name, content in style_bundle.items() if content]
    user_sections.append("## 5. L2 风格策略约束\n" + "\n\n".join(style_parts))

    fx_prompt_block = str(context.get("fx_prompt_block") or "").strip()
    if fx_prompt_block:
        user_sections.append("## 5.5 场景特效风格库（FX Style Library）\n" + fx_prompt_block)

    preferred_paradigms = ((brief.get("editing") or {}).get("preferred_paradigms")) or []
    pref_hint = ""
    if isinstance(preferred_paradigms, list) and preferred_paradigms:
        pref_hint = f"\n\n【用户与 AI 导演已商定的优先视觉范式组合】：{json.dumps(preferred_paradigms, ensure_ascii=False)}。请优先按此组合分配各幕镜头的 `motion_spec.stage_container`。"
    user_sections.append("## 5.6 可插拔视觉表达范式库（支持单条视频自由混搭）\n" + build_paradigm_prompt_block() + pref_hint)

    from engine.contracts.aesthetic_rules import build_aesthetic_prompt_block
    from engine.contracts.vault_models import normalize_content_locale
    from engine.skills.three_vault import build_three_vault_prompt_block
    vault_refs = ((brief.get("editing") or {}).get("three_vault_refs")) or []
    wf_root = Path(__file__).resolve().parents[1]
    user_sections.append("## 5.7 3D 视觉灵感与模型参考仓库\n" + build_three_vault_prompt_block(wf_root, selected_ids=vault_refs if isinstance(vault_refs, list) else None))
    user_sections.append("## 5.8 动态视觉美学宪章（去 PPT 化硬约束）\n" + build_aesthetic_prompt_block(wf_root))

    content_locale = normalize_content_locale(((brief.get("content") or {}).get("content_locale")) or "auto")
    if content_locale == "en-US":
        user_sections.append(
            "## 5.9 成片输出语言锁定（English Global Output Mode）\n"
            "- 用户已锁定本企划的成片输出语言为 **English (en-US)**。\n"
            "- 请确保所有面向观众的屏幕大字（`headline`、`subline`、`callouts`）与口播旁白/字幕（`narration_text`）全部采用地道、精炼、富有节奏感的英文商业广告表达（单条大字 ≤ 6 个英文词），绝不混杂中文。"
        )
    elif content_locale == "zh-CN":
        user_sections.append(
            "## 5.9 成片输出语言锁定（简体中文输出模式）\n"
            "- 请确保所有面向观众的屏幕大字与口播旁白/字幕采用凝练有力的简体中文表达。"
        )

    user_sections.append(
        "## 6. 输出要求\n"
        "请直接输出完整的 edit-blueprint.yaml 内容，确保 beats[] 与 assembly_plan.shots[] 逻辑自洽且全部通过强校验。\n"
        "重要要求：请综合【项目背景 + 全部素材的视觉识意 + 用户对话目标】，在顶层输出 `style_reasoning` 字段（简体中文 2~3 句），"
        "明确阐述为何选择该主 FX 风格以及单镜 `motion_spec.fx_style` 混搭策略（尤其当用户选择 `fx_style: auto` 时必须给出清晰推理依据）。"
    )

    return [{"role": "system", "content": system_prompt}, {"role": "user", "content": "\n\n".join(user_sections)}]


def generate_edit_blueprint(
    workspace_root: Path,
    workflow_root: Path,
    llm_client: Optional[OpenAICompatibleAdapter] = None,
    mock_response_provider: Optional[MockResponseProvider] = None,
    max_retries: Optional[int] = None,
) -> BlueprintPlanResult:
    """运行 Stage 2 分镜规划并落盘 production/edit-blueprint.yaml。"""
    context = assemble_planner_context(workspace_root=workspace_root, workflow_root=workflow_root)
    brief = context["brief"]
    media_audit = context["media_audit"]
    messages = build_planner_messages(context)

    if llm_client is None:
        cfg = load_llm_config(workspace_root=workspace_root, workflow_root=workflow_root)
        llm_client = OpenAICompatibleAdapter(config=cfg, mock_response_provider=mock_response_provider)

    style_profile = context["style_descriptor"].profile

    def _validator(raw_text: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
        parsed, parse_errors = parse_blueprint_response(raw_text)
        if parse_errors or parsed is None:
            return None, parse_errors
        val_errors = validate_edit_blueprint(parsed, brief=brief, media_audit=media_audit, style_profile=style_profile)
        if val_errors:
            return None, val_errors
        return normalize_blueprint(parsed, brief=brief), []

    effective_retries = DEFAULT_MAX_RETRIES if max_retries is None else max_retries
    gen_res: LLMGenerationResult = llm_client.chat_with_validation(messages=messages, validator=_validator, max_retries=effective_retries)
    blueprint: Dict[str, Any] = gen_res.parsed
    goal_text = str(((brief.get("content") or {}).get("goal")) or "").strip()
    compile_blueprint_cinema_directives(blueprint, goal=goal_text)
    from engine.cinema.aesthetic_linter import lint_and_harmonize_blueprint
    lint_and_harmonize_blueprint(blueprint, media_audit=media_audit, brief=brief)
    work_dir = resolve_effective_work_dir(workspace_root)
    blueprint_path = save_approved_blueprint(work_dir, blueprint)

    return BlueprintPlanResult(
        blueprint_path=blueprint_path,
        blueprint=blueprint,
        model=gen_res.model,
        attempts=gen_res.attempts,
        retries=gen_res.retries,
        used_mock=gen_res.used_mock,
    )


__all__ = [
    "ALLOWED_SHOT_KINDS",
    "BlueprintPlanResult",
    "KINETIC_MOTION_REQUIRED_FIELDS",
    "STYLE_REF_FILES",
    "_extract_shot_duration",
    "_is_kinetic_metaphor_style",
    "assemble_planner_context",
    "build_planner_messages",
    "collect_valid_media_refs",
    "collect_visual_media_filenames",
    "generate_edit_blueprint",
    "normalize_blueprint",
    "parse_blueprint_response",
    "validate_edit_blueprint",
]
