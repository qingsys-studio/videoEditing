"""确定性美学巡检与自动调和器（AestheticLinter）：在渲染前以程序硬约束落地美学宪章。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _build_asset_analysis_index(media_audit: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """按文件名与相对路径建立素材视觉分析索引。"""
    index: Dict[str, Dict[str, Any]] = {}
    assets = media_audit.get("assets") or {}
    for cat in ("image", "video"):
        for item in assets.get(cat) or []:
            if not isinstance(item, dict):
                continue
            fn = str(item.get("filename") or "").strip()
            rel = str(item.get("relative_path") or "").strip()
            if fn:
                index[fn] = item
            if rel:
                index[rel] = item
    return index


def _extract_shot_asset_name(shot: Dict[str, Any]) -> str:
    ms = shot.get("motion_spec") or {}
    props = ms.get("props") or {}
    sa = str(props.get("screenshot_asset") or "").strip()
    if sa:
        return Path(sa).name
    sas = props.get("screenshot_assets")
    if isinstance(sas, list) and sas:
        return Path(str(sas[0])).name
    src = str(shot.get("source_asset") or "").strip()
    return Path(src).name if src else ""


def _pick_roi_center(roi_boxes: List[Dict[str, Any]]) -> Optional[Tuple[float, float]]:
    if not roi_boxes:
        return None
    target = roi_boxes[0]
    for r in roi_boxes:
        if str(r.get("role") or "") in ("after_3d_output", "hero_subject"):
            target = r
            break
    box = target.get("box")
    if isinstance(box, list) and len(box) >= 4:
        cx = max(0.12, min(0.88, float(box[0]) + float(box[2]) * 0.5))
        cy = max(0.15, min(0.82, float(box[1]) + float(box[3]) * 0.5))
        return round(cx, 3), round(cy, 3)
    return None


def _pick_left_right_rois(
    roi_boxes: List[Dict[str, Any]],
) -> Tuple[Optional[List[float]], Optional[List[float]]]:
    left_box: Optional[List[float]] = None
    right_box: Optional[List[float]] = None
    for r in roi_boxes:
        box = r.get("box")
        if not (isinstance(box, list) and len(box) >= 4):
            continue
        role = str(r.get("role") or "").lower()
        if role == "before_2d_input" and left_box is None:
            left_box = [float(v) for v in box[:4]]
        elif role == "after_3d_output" and right_box is None:
            right_box = [float(v) for v in box[:4]]
    if left_box is None and right_box is None and len(roi_boxes) >= 2:
        sorted_rois = sorted(
            [r for r in roi_boxes if isinstance(r.get("box"), list) and len(r["box"]) >= 4],
            key=lambda x: float(x["box"][0]),
        )
        if len(sorted_rois) >= 2:
            left_box = [float(v) for v in sorted_rois[0]["box"][:4]]
            right_box = [float(v) for v in sorted_rois[-1]["box"][:4]]
    return left_box, right_box


def lint_and_harmonize_blueprint(
    blueprint: Dict[str, Any],
    media_audit: Dict[str, Any],
    brief: Dict[str, Any],
) -> Dict[str, Any]:
    """对 edit-blueprint 执行确定性美学巡检与自动修正，消除 PPT 页眉、盲放大与黑白硬撞。"""
    style_id = str((brief.get("editing") or {}).get("skill") or "").strip().lower()
    allow_ppt_header = style_id == "observational-info-short"
    asset_index = _build_asset_analysis_index(media_audit)
    all_images = [
        str(it.get("filename") or "")
        for it in ((media_audit.get("assets") or {}).get("image") or [])
        if isinstance(it, dict) and it.get("filename")
    ]
    hero_fallback = all_images[-1] if all_images else ""

    fixes: List[str] = []
    shots = (blueprint.get("assembly_plan") or {}).get("shots") or []
    container_counts: Dict[str, int] = {}
    has_voxel_builder = any(
        str(((s.get("motion_spec") or {}).get("stage_container") or "")).strip().lower() == "voxel_scene_builder_3d"
        for s in shots
        if isinstance(s, dict)
    )

    for idx, shot in enumerate(shots):
        if not isinstance(shot, dict) or str(shot.get("shot_kind") or "") != "motion_graphic":
            continue
        shot_id = str(shot.get("shot_id") or f"S{idx + 1:02d}")
        ms = shot.setdefault("motion_spec", {})
        props = ms.setdefault("props", {})
        container = str(ms.get("stage_container") or "").strip().lower()

        # 1. 去 PPT 页眉铁律（默认禁用左上角栏目标题与右上角胶囊标签）
        if not allow_ppt_header:
            props["ppt_header"] = False
            props["show_corner_pill"] = False

        # 2. 注入多模态识别出的 ROI 坐标与底色明暗信息
        asset_name = _extract_shot_asset_name(shot)
        asset_meta = asset_index.get(asset_name) or {}
        va = asset_meta.get("visual_analysis") if isinstance(asset_meta.get("visual_analysis"), dict) else {}
        surface_tone = str(va.get("surface_tone") or "mixed")
        layout_pattern = str(va.get("layout_pattern") or "single_focus")
        roi_boxes = va.get("roi_boxes") if isinstance(va.get("roi_boxes"), list) else []
        props["surface_tone"] = surface_tone
        if surface_tone == "light_white" and container == "crisp_ui":
            props["board_theme"] = "light"

        if roi_boxes:
            props.setdefault("roi_boxes", roi_boxes)
            center = _pick_roi_center(roi_boxes)
            if center is not None and container in ("crisp_ui", "ui_popout_25d", "macro_magnifier"):
                props["focus_x"], props["focus_y"] = center
                fixes.append(f"{shot_id}: 注入多模态 ROI 焦点坐标 ({center[0]}, {center[1]}) 替代默认盲区")
            left_b, right_b = _pick_left_right_rois(roi_boxes)
            if left_b and right_b:
                props.setdefault("roi_left", left_b)
                props.setdefault("roi_right", right_b)

        # 3. 静态左右对比图演活：最多升级 2 个镜头为 roi_reveal_2d，杜绝单调重复
        if (
            layout_pattern == "left_2d_right_3d"
            and container in ("crisp_ui", "ui_popout_25d")
            and container_counts.get("roi_reveal_2d", 0) < 2
            and not allow_ppt_header
        ):
            ms["stage_container"] = "roi_reveal_2d"
            container = "roi_reveal_2d"
            fixes.append(f"{shot_id}: 检测到 left_2d_right_3d 静态对比图，自动升级为 roi_reveal_2d 因果演活舞台")

        # 4. 舞台多样性铁律：同片 roi_reveal_2d 超过 2 次时自动分流至 3D 搭建或暖白手稿/代码扫描
        if container == "roi_reveal_2d" and container_counts.get("roi_reveal_2d", 0) >= 2 and not allow_ppt_header:
            if not has_voxel_builder:
                ms["stage_container"] = "voxel_scene_builder_3d"
                props.setdefault("blueprint_preset", "expo_booth_assembly")
                container = "voxel_scene_builder_3d"
                has_voxel_builder = True
                fixes.append(f"{shot_id}: 触发舞台多样性门禁（roi_reveal_2d 已达上限 2 次），升级为 voxel_scene_builder_3d 3D 场景拔地搭建")
            elif container_counts.get("editorial_paper_canvas", 0) == 0:
                ms["stage_container"] = "editorial_paper_canvas"
                props["paper_tone"] = "warm_cream"
                container = "editorial_paper_canvas"
                fixes.append(f"{shot_id}: 触发舞台多样性门禁，分流为 editorial_paper_canvas 暖米白手稿画布")
            else:
                ms["stage_container"] = "crisp_ui"
                props["board_theme"] = "light"
                container = "crisp_ui"
                fixes.append(f"{shot_id}: 触发舞台多样性门禁，分流为浅色无黑边 crisp_ui 特写")

        # 5. 开场 3D 雕塑升级：若开场第 1 镜为无图 studio_pbr_showcase，自动升级为震撼 3D 体素/展台拔地生长
        if idx == 0 and container == "studio_pbr_showcase" and not asset_name and not allow_ppt_header and not has_voxel_builder:
            ms["stage_container"] = "voxel_scene_builder_3d"
            props.setdefault("blueprint_preset", "expo_booth_assembly" if all_images else "voxel_cat_desk")
            if hero_fallback:
                props.setdefault("screenshot_asset", hero_fallback)
            container = "voxel_scene_builder_3d"
            has_voxel_builder = True
            fixes.append(f"{shot_id}: 开场无图 3D 升级为 voxel_scene_builder_3d（线框->积木飞入->PBR实体化生长）")

        # 6. 底色融合律：浅白底图遇到 infinite_canvas 时自动升级暖米白手稿画布
        if surface_tone == "light_white" and container == "infinite_canvas" and not allow_ppt_header:
            ms["stage_container"] = "editorial_paper_canvas"
            props["paper_tone"] = "warm_cream"
            container = "editorial_paper_canvas"
            fixes.append(f"{shot_id}: 检测到浅白底素材，自动融合为 editorial_paper_canvas 暖米白手稿画布")

        # 7. 消灭其余空心 3D 大石头
        if container == "studio_pbr_showcase" and not asset_name and hero_fallback:
            props["screenshot_asset"] = hero_fallback
            fixes.append(f"{shot_id}: studio_pbr_showcase 缺少主题画面，自动绑定核心全景素材 {hero_fallback} 作 3D 展台")

        container_counts[container] = container_counts.get(container, 0) + 1

        # 6. 标题长度克制（超 14 字截断防拥挤）
        hl = str(props.get("headline") or "").strip()
        if len(hl) > 16:
            props["headline"] = hl[:14].rstrip("，。、 ")
            fixes.append(f"{shot_id}: 精简过长标题至 14 字以内保持画面呼吸感")

    blueprint["aesthetic_lint_report"] = {
        "charter": "vibe_editorial_cinema_v1",
        "auto_fixes_count": len(fixes),
        "auto_fixes": fixes,
    }
    return blueprint
