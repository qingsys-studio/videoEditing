"""Edit Blueprint 确定性解析、强校验与规范化契约模块。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import re

import yaml


ALLOWED_SHOT_KINDS = {"footage", "motion_graphic"}
KINETIC_MOTION_REQUIRED_FIELDS = (
    "template_id",
    "visual_metaphor",
    "stage_container",
    "camera_rig",
    "lookdev_preset",
    "props",
)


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

    for field in ("version", "production_id", "style", "beats", "capability_requirements", "assembly_plan"):
        if field not in blueprint or blueprint[field] is None:
            errors.append(f"缺少必填顶层字段: {field}")

    style_obj = blueprint.get("style")
    if not isinstance(style_obj, dict) or not str(style_obj.get("skill") or "").strip():
        errors.append("style.skill 必须为非空字符串")

    if not isinstance(blueprint.get("capability_requirements"), dict):
        errors.append("capability_requirements 必须为对象字典（可为空字典 {}）")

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
            errors.append(f"shot '{sid or idx}' 必须提供大于 0 的 timeline_duration_sec 或 duration_sec")

        src_range = shot.get("source_range")
        if src_range is not None:
            if not isinstance(src_range, dict):
                errors.append(f"shot '{sid or idx}' 的 source_range 必须为对象字典")
            else:
                in_sec, out_sec = src_range.get("in_sec"), src_range.get("out_sec")
                try:
                    in_f, out_f = float(in_sec), float(out_sec)
                    if in_f < 0 or out_f <= in_f:
                        errors.append(f"shot '{sid or idx}' 的 source_range 非法: in_sec={in_sec}, out_sec={out_sec}")
                except (TypeError, ValueError):
                    errors.append(f"shot '{sid or idx}' 的 source_range 必须包含数值 in_sec 和 out_sec")

        shot_kind = str(shot.get("shot_kind") or "footage").strip()
        if shot_kind not in ALLOWED_SHOT_KINDS:
            errors.append(f"shot '{sid or idx}' 的 shot_kind '{shot_kind}' 非法，仅允许: {', '.join(sorted(ALLOWED_SHOT_KINDS))}")
        elif shot_kind == "footage":
            src_asset = str(shot.get("source_asset") or "").strip()
            if not src_asset:
                errors.append(f"footage 镜头 '{sid or idx}' 缺少 source_asset")
            else:
                norm_asset = src_asset.replace("\\", "/")
                if src_asset not in valid_media and norm_asset not in valid_media:
                    errors.append(f"footage 镜头 '{sid or idx}' 引用了不存在的素材 '{src_asset}'（不在 media-audit.json 清单中）")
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
                                errors.append(f"motion_graphic 镜头 '{sid or idx}' 的 motion_spec.props 必须为字典")
                        elif not isinstance(val, str) or not val.strip():
                            errors.append(f"motion_graphic 镜头 '{sid or idx}' 的 motion_spec 缺少必填字段 '{req_key}'")
                sfx_cues = motion_spec.get("sfx_cues")
                if sfx_cues is not None:
                    if not isinstance(sfx_cues, list):
                        errors.append(f"motion_graphic 镜头 '{sid or idx}' 的 motion_spec.sfx_cues 必须为数组")
                    else:
                        for s_idx, cue in enumerate(sfx_cues):
                            if not isinstance(cue, dict) or not str(cue.get("type") or "").strip():
                                errors.append(f"motion_graphic 镜头 '{sid or idx}' 的 sfx_cues[{s_idx}] 缺少有效 type")

    brief_prod_id = str((brief.get("production") or {}).get("id") or "").strip()
    bp_prod_id = str(blueprint.get("production_id") or "").strip()
    if brief_prod_id and bp_prod_id and brief_prod_id != bp_prod_id:
        errors.append(f"blueprint.production_id '{bp_prod_id}' 与 brief.production.id '{brief_prod_id}' 不一致")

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
