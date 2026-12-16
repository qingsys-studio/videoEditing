"""Stage 2 分镜蓝图规划器与确定性校验器。

负责：
1. 聚合 brief.yaml、media-audit.json、asr-timing-evidence.json（可选）、冻结文稿（可选）
   以及选定 L2 风格包的 SKILL.md / style-profile.yaml / capability-policy.yaml /
   references/01~03 核心决策文档。
2. 通过 OpenAI 兼容定点 LLM 适配器生成符合 templates/edit-blueprint.yaml 契约的蓝图。
3. 执行强校验（validate_edit_blueprint），拦截幻觉素材名、非法时长、孤儿 beat_id、
   缺失 motion_spec 等错误，并借助适配器自愈重试循环修正。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
import json
import re

import yaml

from engine.fx_library import build_fx_library_prompt_block  # noqa: E402
from engine.llm_adapter import (
    DEFAULT_MAX_RETRIES,
    LLMGenerationResult,
    MockResponseProvider,
    OpenAICompatibleAdapter,
    load_llm_config,
)
from engine.state_machine import resolve_production_dir
from engine.style_registry import StyleDescriptor, resolve_style


ALLOWED_SHOT_KINDS = {"footage", "motion_graphic"}
STYLE_REF_FILES = (
    "01-directing.md",
    "02-visual-language.md",
    "03-editing-rhythm.md",
    "04-typography-graphics.md",
    "05-sound-music.md",
)
KINETIC_MOTION_REQUIRED_FIELDS = (
    "template_id",
    "visual_metaphor",
    "stage_container",
    "camera_rig",
    "lookdev_preset",
    "props",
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


def collect_valid_media_refs(media_audit: Dict[str, Any]) -> Set[str]:
    """从 media-audit.json 提取全部真实存在的合法素材引用白名单。"""
    valid: Set[str] = set()
    assets_map = media_audit.get("assets") or {}
    if not isinstance(assets_map, dict):
        return valid

    for category in ("video", "image", "audio", "subtitle", "script", "other"):
        items = assets_map.get(category) or []
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            for key in ("filename", "relative_path", "absolute_path"):
                val = item.get(key)
                if isinstance(val, str) and val.strip():
                    norm = val.strip()
                    valid.add(norm)
                    valid.add(norm.replace("\\", "/"))
    return valid


def collect_visual_media_filenames(media_audit: Dict[str, Any]) -> List[str]:
    """提取适合画面分镜引用的视频/图片素材文件名清单（供 Prompt 白名单展示）。"""
    names: List[str] = []
    assets_map = media_audit.get("assets") or {}
    for category in ("video", "image"):
        for item in (assets_map.get(category) or []):
            if isinstance(item, dict):
                rel = item.get("relative_path") or item.get("filename")
                if rel:
                    names.append(str(rel))
    return names


def parse_blueprint_response(raw_text: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """从模型原始文本中剥离 Markdown 围栏并解析为 YAML/JSON 字典。"""
    text = raw_text.strip()
    if not text:
        return None, ["模型输出为空文本"]

    fence = re.search(r"```(?:yaml|yml|json)?\s*\r?\n(.*?)\r?\n```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()

    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return None, [f"YAML/JSON 解析失败: {exc}"]

    if not isinstance(parsed, dict):
        return None, [f"顶层结构必须为对象字典，实际为 {type(parsed).__name__}"]

    return parsed, []


def _extract_shot_duration(shot: Dict[str, Any]) -> Optional[float]:
    """读取镜头的时长字段（兼容 timeline_duration_sec 与 duration_sec）。"""
    for key in ("timeline_duration_sec", "duration_sec"):
        val = shot.get(key)
        if val is not None and not isinstance(val, bool):
            try:
                return float(val)
            except (TypeError, ValueError):
                return -1.0
    return None


def _is_kinetic_metaphor_style(
    blueprint: Dict[str, Any],
    brief: Dict[str, Any],
    style_profile: Optional[Dict[str, Any]] = None,
) -> bool:
    """判断当前风格是否开启高动效 / 视觉隐喻强制策略。"""
    style_id = str(
        ((blueprint.get("style") or {}).get("skill"))
        or ((brief.get("editing") or {}).get("skill"))
        or ""
    ).strip()
    if style_id == "product-launch-kinetic":
        return True
    if isinstance(style_profile, dict):
        axes = style_profile.get("taste_axes") or {}
        tp = style_profile.get("taste_profile") or {}
        if axes.get("metaphor_over_literal") == "strong" or axes.get("kinetic_over_static") == "strong":
            return True
        if tp.get("graphic_expressiveness") in ("high", "very-high"):
            return True
    return False


def validate_edit_blueprint(
    blueprint: Any,
    brief: Dict[str, Any],
    media_audit: Dict[str, Any],
    style_profile: Optional[Dict[str, Any]] = None,
    require_full_media_coverage: bool = True,
) -> List[str]:
    """对 edit-blueprint 进行确定性强校验，返回错误列表（空列表表示通过）。"""
    errors: List[str] = []
    if not isinstance(blueprint, dict):
        return ["blueprint 必须是 YAML/JSON 对象字典"]

    # 1. 顶层必填字段
    for field in ("version", "production_id", "style", "beats", "capability_requirements", "assembly_plan"):
        if field not in blueprint or blueprint[field] is None:
            errors.append(f"缺少必填顶层字段: {field}")

    style_obj = blueprint.get("style")
    if not isinstance(style_obj, dict) or not str(style_obj.get("skill") or "").strip():
        errors.append("style.skill 必须为非空字符串")

    if not isinstance(blueprint.get("capability_requirements"), dict):
        errors.append("capability_requirements 必须为对象字典（可为空字典 {}）")

    # 2. beats 校验
    beats = blueprint.get("beats")
    beat_ids: Set[str] = set()
    if not isinstance(beats, list) or len(beats) == 0:
        errors.append("beats 必须为非空数组")
    else:
        for idx, beat in enumerate(beats):
            if not isinstance(beat, dict):
                errors.append(f"beats[{idx}] 必须为对象字典")
                continue
            bid = str(beat.get("beat_id") or "").strip()
            if not bid:
                errors.append(f"beats[{idx}] 缺少非空 beat_id")
                continue
            if bid in beat_ids:
                errors.append(f"beats[{idx}] 的 beat_id '{bid}' 重复")
            beat_ids.add(bid)

    # 3. assembly_plan.shots 校验
    assembly_plan = blueprint.get("assembly_plan")
    shots = assembly_plan.get("shots") if isinstance(assembly_plan, dict) else None
    if not isinstance(shots, list) or len(shots) == 0:
        errors.append("assembly_plan.shots 必须为非空数组")
        return errors

    valid_media = collect_valid_media_refs(media_audit)
    seen_shot_ids: Set[str] = set()

    for idx, shot in enumerate(shots):
        if not isinstance(shot, dict):
            errors.append(f"assembly_plan.shots[{idx}] 必须为对象字典")
            continue

        sid = str(shot.get("shot_id") or "").strip()
        if not sid:
            errors.append(f"assembly_plan.shots[{idx}] 缺少非空 shot_id")
        elif sid in seen_shot_ids:
            errors.append(f"assembly_plan.shots[{idx}] 的 shot_id '{sid}' 重复")
        else:
            seen_shot_ids.add(sid)

        bid = str(shot.get("beat_id") or "").strip()
        if not bid:
            errors.append(f"shot '{sid or idx}' 缺少 beat_id")
        elif beat_ids and bid not in beat_ids:
            errors.append(f"shot '{sid or idx}' 的 beat_id '{bid}' 未在 beats[] 中定义")

        dur = _extract_shot_duration(shot)
        if dur is None or dur <= 0:
            errors.append(
                f"shot '{sid or idx}' 必须提供大于 0 的 timeline_duration_sec 或 duration_sec"
            )

        src_range = shot.get("source_range")
        if src_range is not None:
            if not isinstance(src_range, dict):
                errors.append(f"shot '{sid or idx}' 的 source_range 必须为对象字典")
            else:
                in_sec = src_range.get("in_sec")
                out_sec = src_range.get("out_sec")
                try:
                    in_f = float(in_sec)
                    out_f = float(out_sec)
                    if in_f < 0 or out_f <= in_f:
                        errors.append(
                            f"shot '{sid or idx}' 的 source_range 非法: in_sec={in_sec}, out_sec={out_sec}"
                        )
                except (TypeError, ValueError):
                    errors.append(f"shot '{sid or idx}' 的 source_range 必须包含数值 in_sec 和 out_sec")

        shot_kind = str(shot.get("shot_kind") or "footage").strip()
        if shot_kind not in ALLOWED_SHOT_KINDS:
            errors.append(
                f"shot '{sid or idx}' 的 shot_kind '{shot_kind}' 非法，仅允许: {', '.join(sorted(ALLOWED_SHOT_KINDS))}"
            )
        elif shot_kind == "footage":
            src_asset = str(shot.get("source_asset") or "").strip()
            if not src_asset:
                errors.append(f"footage 镜头 '{sid or idx}' 缺少 source_asset")
            else:
                norm_asset = src_asset.replace("\\", "/")
                if src_asset not in valid_media and norm_asset not in valid_media:
                    errors.append(
                        f"footage 镜头 '{sid or idx}' 引用了不存在的素材 '{src_asset}'（不在 media-audit.json 清单中）"
                    )
        elif shot_kind == "motion_graphic":
            motion_spec = shot.get("motion_spec")
            if not isinstance(motion_spec, dict) or not motion_spec:
                errors.append(f"motion_graphic 镜头 '{sid or idx}' 必须包含非空的 motion_spec 字典字段")
            else:
                if _is_kinetic_metaphor_style(blueprint, brief, style_profile=style_profile):
                    for req_key in KINETIC_MOTION_REQUIRED_FIELDS:
                        val = motion_spec.get(req_key)
                        if req_key == "props":
                            if not isinstance(val, dict):
                                errors.append(
                                    f"motion_graphic 镜头 '{sid or idx}' 的 motion_spec.props 必须为字典"
                                )
                        elif not isinstance(val, str) or not val.strip():
                            errors.append(
                                f"motion_graphic 镜头 '{sid or idx}' 的 motion_spec 缺少必填字段 '{req_key}'"
                            )
                sfx_cues = motion_spec.get("sfx_cues")
                if sfx_cues is not None:
                    if not isinstance(sfx_cues, list):
                        errors.append(f"motion_graphic 镜头 '{sid or idx}' 的 motion_spec.sfx_cues 必须为数组")
                    else:
                        for s_idx, cue in enumerate(sfx_cues):
                            if not isinstance(cue, dict) or not str(cue.get("type") or "").strip():
                                errors.append(
                                    f"motion_graphic 镜头 '{sid or idx}' 的 sfx_cues[{s_idx}] 缺少有效 type"
                                )

    # 校验 production_id 与 Brief 一致（若 Brief 中已定义）
    brief_prod_id = str((brief.get("production") or {}).get("id") or "").strip()
    bp_prod_id = str(blueprint.get("production_id") or "").strip()
    if brief_prod_id and bp_prod_id and brief_prod_id != bp_prod_id:
        errors.append(
            f"blueprint.production_id '{bp_prod_id}' 与 brief.production.id '{brief_prod_id}' 不一致"
        )

    # 4. 素材 100% 覆盖门禁（支持 source_asset、screenshot_asset 与 screenshot_assets[]）
    if require_full_media_coverage:
        referenced_norm: Set[str] = set()
        for shot in shots:
            if not isinstance(shot, dict):
                continue
            sa = shot.get("source_asset")
            if isinstance(sa, str) and sa.strip():
                referenced_norm.add(sa.strip().replace("\\", "/"))
                referenced_norm.add(Path(sa.strip()).name)
            ms = shot.get("motion_spec") or {}
            props = ms.get("props") if isinstance(ms, dict) and isinstance(ms.get("props"), dict) else {}
            one_img = props.get("screenshot_asset")
            if isinstance(one_img, str) and one_img.strip():
                referenced_norm.add(one_img.strip().replace("\\", "/"))
                referenced_norm.add(Path(one_img.strip()).name)
            multi_imgs = props.get("screenshot_assets")
            if isinstance(multi_imgs, list):
                for img_ref in multi_imgs:
                    if isinstance(img_ref, str) and img_ref.strip():
                        referenced_norm.add(img_ref.strip().replace("\\", "/"))
                        referenced_norm.add(Path(img_ref.strip()).name)

        uncovered: List[str] = []
        assets_map = media_audit.get("assets") or {}
        for cat in ("video", "image"):
            for item in (assets_map.get(cat) or []):
                if not isinstance(item, dict):
                    continue
                fname = str(item.get("filename") or "").strip()
                rel = str(item.get("relative_path") or "").strip().replace("\\", "/")
                abs_p = str(item.get("absolute_path") or "").strip().replace("\\", "/")
                if not any(k in referenced_norm for k in (fname, rel, abs_p) if k):
                    uncovered.append(rel or fname)
        if uncovered:
            errors.append(
                f"素材覆盖不足（要求 100% 覆盖有效画面素材），以下素材未被任何镜头引用（可在 multi_screen_cascade 中用 screenshot_assets[] 组合展示）: {', '.join(uncovered)}"
            )

    return errors


def normalize_blueprint(blueprint: Dict[str, Any], brief: Dict[str, Any]) -> Dict[str, Any]:
    """在不改变语义的前提下规范化字段，确保与 pacing-qa / assembly_plan 模板完全兼容。"""
    normalized = dict(blueprint)
    normalized.setdefault("version", 1)
    brief_prod_id = (brief.get("production") or {}).get("id")
    if brief_prod_id and not normalized.get("production_id"):
        normalized["production_id"] = brief_prod_id

    assembly = normalized.get("assembly_plan")
    if isinstance(assembly, dict) and isinstance(assembly.get("shots"), list):
        for shot in assembly["shots"]:
            if not isinstance(shot, dict):
                continue
            shot.setdefault("shot_kind", "footage")
            if "timeline_duration_sec" not in shot and "duration_sec" in shot:
                shot["timeline_duration_sec"] = float(shot["duration_sec"])
            elif "duration_sec" not in shot and "timeline_duration_sec" in shot:
                shot["duration_sec"] = float(shot["timeline_duration_sec"])
    return normalized


def assemble_planner_context(
    workspace_root: Path,
    workflow_root: Path,
) -> Dict[str, Any]:
    """聚合 Stage 2 规划所需的全部业务输入与 L2 风格约束。"""
    production_dir = resolve_production_dir(workspace_root)
    brief = _load_yaml_required(production_dir / "brief.yaml")
    media_audit = _load_json_required(production_dir / "media-audit.json")

    style_id = str((brief.get("editing") or {}).get("skill") or "").strip()
    style_desc: StyleDescriptor = resolve_style(
        style_id=style_id,
        workspace_root=workspace_root,
        workflow_root=workflow_root,
    )

    # 加载 L2 核心约束文档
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

    # 可选：旁白时间戳证据
    asr_path = production_dir / "asr-timing-evidence.json"
    asr_evidence = None
    if asr_path.is_file():
        try:
            asr_evidence = json.loads(asr_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            asr_evidence = None

    # 可选：冻结文稿正文
    script_text = ""
    script_path_str = str(((brief.get("assets") or {}).get("script") or {}).get("path") or "").strip()
    if script_path_str:
        script_text = _read_text_optional(Path(script_path_str), max_chars=6000)

    # 可选：场景特效风格库指南（支持 --fx-style auto / 单选 / 多选 fx_styles[] 混搭）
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

    visual_whitelist = collect_visual_media_filenames(media_audit)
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
    is_kinetic = _is_kinetic_metaphor_style({}, brief, style_profile=style_profile)
    kinetic_rule = (
        "7. 当前风格启用高动效/隐喻策略：\n"
        "   - 每个 motion_graphic 镜头的 motion_spec 必须包含 template_id, visual_metaphor, stage_container, camera_rig, lookdev_preset, props，并推荐提供 sfx_cues[]。\n"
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
    )

    # 构建带语义描述的素材明细列表
    detailed_visuals = []
    assets_map = media_audit.get("assets") or {}
    for cat in ("video", "image"):
        for item in (assets_map.get(cat) or []):
            if isinstance(item, dict):
                entry = {"type": cat, "filename": item.get("filename"), "relative_path": item.get("relative_path")}
                if item.get("semantic_description"):
                    entry["semantic_description"] = item["semantic_description"]
                detailed_visuals.append(entry)

    user_sections: List[str] = [
        "## 1. Production Brief\n```yaml\n"
        + yaml.safe_dump(brief, allow_unicode=True, sort_keys=False)
        + "```",
        "## 2. 真实素材审计清单（必须 100% 覆盖全部有效 video/image 素材，严禁编造文件名）\n"
        + f"- 可用画面素材（含多模态/人工识意）:\n```json\n{json.dumps(detailed_visuals, ensure_ascii=False, indent=2)}\n```\n"
        + f"- 全部已审计文件名: {json.dumps(all_valid_assets, ensure_ascii=False)}\n",
    ]

    proj_ctx = ((brief.get("content") or {}).get("project_context") or {}).get("summary_text")
    if isinstance(proj_ctx, str) and proj_ctx.strip():
        user_sections.append(f"## 2.5 项目背景文档（--context 注入）\n{proj_ctx.strip()}")

    if script_text:
        user_sections.append(f"## 3. 冻结文稿 / 旁白脚本\n```text\n{script_text}\n```")

    if asr_evidence is not None:
        asr_preview = json.dumps(asr_evidence, ensure_ascii=False)[:3000]
        user_sections.append(f"## 4. 旁白时间戳证据（asr-timing-evidence.json）\n```json\n{asr_preview}\n```")

    style_parts = []
    for rel_name, content in style_bundle.items():
        if content:
            style_parts.append(f"### {rel_name}\n{content}")
    user_sections.append("## 5. L2 风格策略约束\n" + "\n\n".join(style_parts))

    fx_prompt_block = str(context.get("fx_prompt_block") or "").strip()
    if fx_prompt_block:
        user_sections.append("## 5.5 场景特效风格库（FX Style Library）\n" + fx_prompt_block)

    user_sections.append(
        "## 6. 输出要求\n"
        "请直接输出完整的 edit-blueprint.yaml 内容，确保 beats[] 与 assembly_plan.shots[] 逻辑自洽且全部通过强校验。\n"
        "重要要求：请综合【项目背景 + 全部素材的视觉识意 + 用户对话目标】，在顶层输出 `style_reasoning` 字段（简体中文 2~3 句），"
        "明确阐述为何选择该主 FX 风格以及单镜 `motion_spec.fx_style` 混搭策略（尤其当用户选择 `fx_style: auto` 时必须给出清晰推理依据）。"
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n\n".join(user_sections)},
    ]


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
        llm_client = OpenAICompatibleAdapter(
            config=cfg,
            mock_response_provider=mock_response_provider,
        )

    style_profile = context["style_descriptor"].profile

    def _validator(raw_text: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
        parsed, parse_errors = parse_blueprint_response(raw_text)
        if parse_errors or parsed is None:
            return None, parse_errors
        val_errors = validate_edit_blueprint(
            parsed,
            brief=brief,
            media_audit=media_audit,
            style_profile=style_profile,
        )
        if val_errors:
            return None, val_errors
        return normalize_blueprint(parsed, brief=brief), []

    effective_retries = DEFAULT_MAX_RETRIES if max_retries is None else max_retries
    gen_res: LLMGenerationResult = llm_client.chat_with_validation(
        messages=messages,
        validator=_validator,
        max_retries=effective_retries,
    )

    blueprint: Dict[str, Any] = gen_res.parsed
    blueprint_path = resolve_production_dir(workspace_root) / "edit-blueprint.yaml"
    blueprint_path.parent.mkdir(parents=True, exist_ok=True)
    blueprint_path.write_text(
        yaml.safe_dump(blueprint, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    return BlueprintPlanResult(
        blueprint_path=blueprint_path,
        blueprint=blueprint,
        model=gen_res.model,
        attempts=gen_res.attempts,
        retries=gen_res.retries,
        used_mock=gen_res.used_mock,
    )
