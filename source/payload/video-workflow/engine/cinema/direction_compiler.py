"""《电影语法 → 程序执行》确定性编译器（Direction-to-Code Compiler）。

职责：
1. 规范化 AI 导演产出的《导演阐述（Director's Treatment）》；
2. 将每镜专业电影拍片语法（景别、运镜、运动模糊、景深拉焦、剪辑逻辑、前景遮挡）
   确定性地编译为 MotionStudio 光学物理壳（OpticalCinemaShell）与 FFmpeg 时间轴参数；
3. 生成人类可读的中文《导演设计 → 程序落地》解释清单，供桌面端单镜工坊透明展示。
"""

from __future__ import annotations

from typing import Any, Dict, List

from engine.contracts.cinema_grammar import (
    CAMERA_MOVE_LABELS,
    CUT_LOGIC_LABELS,
    SHOT_SIZE_LABELS,
)

# 景别 -> 摄影机 FOV 与画面主体缩放系数
_SHOT_SIZE_TABLE: Dict[str, Dict[str, Any]] = {
    "ECU": {"fov": 28, "scale_bias": 1.18, "vignette": 0.65},
    "CU": {"fov": 34, "scale_bias": 1.10, "vignette": 0.55},
    "MCU": {"fov": 40, "scale_bias": 1.04, "vignette": 0.45},
    "MS": {"fov": 45, "scale_bias": 1.00, "vignette": 0.38},
    "WS": {"fov": 54, "scale_bias": 0.94, "vignette": 0.32},
    "EWS": {"fov": 62, "scale_bias": 0.90, "vignette": 0.28},
    "TOP_DOWN": {"fov": 48, "scale_bias": 1.00, "vignette": 0.35},
}

# 运镜 -> 物理阻尼、默认运动模糊强度与 MotionStudio 3D 机位预设
_CAMERA_MOVE_TABLE: Dict[str, Dict[str, Any]] = {
    "dolly_in": {"damping": 18, "stiffness": 70, "blur_px": 4.0, "camera_preset": "dolly_orbit"},
    "whip_pan": {"damping": 12, "stiffness": 160, "blur_px": 14.0, "camera_preset": "flythrough_spline"},
    "orbit_reveal": {"damping": 16, "stiffness": 60, "blur_px": 3.5, "camera_preset": "dolly_orbit"},
    "dolly_zoom": {"damping": 15, "stiffness": 55, "blur_px": 6.5, "camera_preset": "dolly_zoom"},
    "canvas_swoop": {"damping": 14, "stiffness": 95, "blur_px": 11.0, "camera_preset": "flythrough_spline"},
    "tracking_slide": {"damping": 17, "stiffness": 80, "blur_px": 7.5, "camera_preset": "macro_focus"},
    "handheld_push": {"damping": 20, "stiffness": 65, "blur_px": 3.0, "camera_preset": "handheld_breath"},
    "static_lock": {"damping": 24, "stiffness": 90, "blur_px": 0.0, "camera_preset": "handheld_breath"},
}

# 剪辑逻辑 -> FFmpeg xfade 转场名 + J/L-Cut 音频提前偏移
_CUT_LOGIC_TABLE: Dict[str, Dict[str, Any]] = {
    "match_cut": {"transition": "match_cut", "transition_duration_sec": 0.24, "audio_lead_sec": 0.0},
    "j_cut": {"transition": "whip_pan", "transition_duration_sec": 0.26, "audio_lead_sec": 0.30},
    "l_cut": {"transition": "cross_dissolve", "transition_duration_sec": 0.32, "audio_lead_sec": -0.25},
    "whip_cut": {"transition": "whip_pan", "transition_duration_sec": 0.20, "audio_lead_sec": 0.0},
    "action_cut": {"transition": "slide", "transition_duration_sec": 0.22, "audio_lead_sec": 0.0},
    "contrast_cut": {"transition": "glitch_slice", "transition_duration_sec": 0.18, "audio_lead_sec": 0.15},
    "dissolve_breath": {"transition": "cross_dissolve", "transition_duration_sec": 0.38, "audio_lead_sec": 0.0},
}


def normalize_director_treatment(raw: Any, goal: str = "") -> Dict[str, Any]:
    """将 LLM 生成或缺失的《导演阐述》标准化为前端稳定消费的结构。"""
    src = raw if isinstance(raw, dict) else {}
    curve = src.get("emotion_curve")
    if not isinstance(curve, list) or not curve:
        curve = ["01 钩子悬念（高能引入）", "02 空间展开（连续推演）", "03 冲突对比（双层拆解）", "04 情绪收束（电影定格）"]
    color_script = src.get("color_script")
    if not isinstance(color_script, list) or not color_script:
        color_script = ["深空冷青 -> 暖白纸面 -> 琥珀高能 -> 暗金收尾"]
    gaps = src.get("asset_gap_notes")
    if not isinstance(gaps, list):
        gaps = [str(gaps)] if gaps else []
    return {
        "logline": str(src.get("logline") or goal or "以电影连续空间与光学语言重塑叙事节奏").strip(),
        "visual_motif": str(src.get("visual_motif") or "无限画布俯冲 + 双层扫描拆解 + 真实光学运动模糊").strip(),
        "emotion_curve": [str(x).strip() for x in curve if str(x).strip()][:6],
        "color_script": [str(x).strip() for x in color_script if str(x).strip()][:6],
        "anti_ppt_rules": [
            str(x).strip()
            for x in (src.get("anti_ppt_rules") or ["禁止居中静态方框翻页", "使用连续空间俯冲或双层扫描合成", "启用速度驱动运动模糊与前景视差"])
            if str(x).strip()
        ][:5],
        "asset_gap_notes": [str(x).strip() for x in gaps if str(x).strip()][:5],
    }


def compile_shot_cinema_grammar(shot: Dict[str, Any], index: int = 0) -> Dict[str, Any]:
    """将单镜 cinema_grammar 确定性编译为 MotionStudio/FFmpeg 执行指令与中文解释。"""
    raw = shot.get("cinema_grammar") if isinstance(shot.get("cinema_grammar"), dict) else {}
    ms = shot.get("motion_spec") if isinstance(shot.get("motion_spec"), dict) else {}
    stage = str(ms.get("stage_container") or "").strip().lower()

    shot_size = str(raw.get("shot_size") or ("TOP_DOWN" if stage == "infinite_canvas" else "MS")).strip().upper()
    if shot_size not in _SHOT_SIZE_TABLE:
        shot_size = "MS"

    default_move = "canvas_swoop" if stage == "infinite_canvas" else ("tracking_slide" if stage == "split_scan_ar" else "dolly_in")
    camera_move = str(raw.get("camera_move") or default_move).strip().lower()
    if camera_move not in _CAMERA_MOVE_TABLE:
        camera_move = default_move

    cut_logic = str(raw.get("cut_logic") or ("j_cut" if index > 0 and index % 2 == 1 else "match_cut")).strip().lower()
    if cut_logic not in _CUT_LOGIC_TABLE:
        cut_logic = "match_cut"

    rack_focus = str(raw.get("rack_focus") or ("blur_to_sharp" if index in (0, 2) else "none")).strip().lower()
    if rack_focus not in ("none", "blur_to_sharp", "sharp_to_blur", "pull_mid"):
        rack_focus = "none"

    fg_prop = str(raw.get("foreground_prop") or ("bokeh_edge" if stage not in ("crisp_ui", "diagram_canvas") else "none")).strip().lower()
    if fg_prop not in ("none", "bokeh_edge", "desk_silhouette", "lens_flare_bar", "code_glass"):
        fg_prop = "none"

    size_cfg = _SHOT_SIZE_TABLE[shot_size]
    move_cfg = _CAMERA_MOVE_TABLE[camera_move]
    cut_cfg = _CUT_LOGIC_TABLE[cut_logic]

    blur_override = raw.get("motion_blur_strength")
    blur_px = float(blur_override) if blur_override is not None else float(move_cfg["blur_px"])
    blur_px = round(max(0.0, min(20.0, blur_px)), 1)

    # 清晰度铁律保护：crisp_ui / diagram_canvas 默认关闭强虚化与强运动模糊
    if stage in ("crisp_ui", "diagram_canvas"):
        blur_px = min(blur_px, 2.0)
        rack_focus = "none"

    optical_shell = {
        "enabled": True,
        "shot_size": shot_size,
        "fov": int(size_cfg["fov"]),
        "scale_bias": float(size_cfg["scale_bias"]),
        "vignette": float(size_cfg["vignette"]),
        "camera_move": camera_move,
        "spring_damping": int(move_cfg["damping"]),
        "spring_stiffness": int(move_cfg["stiffness"]),
        "motion_blur_px": blur_px,
        "rack_focus": rack_focus,
        "foreground_prop": fg_prop,
    }

    explain: List[str] = [
        f"景别 [{shot_size} · {SHOT_SIZE_LABELS.get(shot_size, shot_size)}] → 编译为 FOV={size_cfg['fov']}°、主体倍率 {size_cfg['scale_bias']}x、暗角 {size_cfg['vignette']}",
        f"运镜 [{CAMERA_MOVE_LABELS.get(camera_move, camera_move)}] → 编译为弹簧阻尼({move_cfg['damping']}/{move_cfg['stiffness']}) + 速度驱动运动模糊 {blur_px}px",
        f"剪辑 [{CUT_LOGIC_LABELS.get(cut_logic, cut_logic)}] → 编译为 {cut_cfg['transition']}({cut_cfg['transition_duration_sec']}s) 转场，音频提前偏移 {cut_cfg['audio_lead_sec']:+.2f}s",
    ]
    if rack_focus != "none":
        explain.append(f"焦点 [Rack Focus: {rack_focus}] → 光学壳自动执行高斯虚焦到锐利拉焦曲线")
    if fg_prop != "none":
        explain.append(f"纵深 [前景遮挡: {fg_prop}] → 叠加高速前景视差层打破平面 PPT 感")

    return {
        "normalized_grammar": {
            "shot_size": shot_size,
            "camera_move": camera_move,
            "cut_logic": cut_logic,
            "rack_focus": rack_focus,
            "foreground_prop": fg_prop,
            "motion_blur_strength": blur_px,
            "director_intent": str(raw.get("director_intent") or ms.get("visual_metaphor") or "").strip(),
        },
        "optical_shell": optical_shell,
        "camera_preset": str(move_cfg["camera_preset"]),
        "transition_in": str(cut_cfg["transition"]),
        "transition_duration_sec": float(cut_cfg["transition_duration_sec"]),
        "audio_lead_sec": float(cut_cfg["audio_lead_sec"]),
        "translation_explain": explain,
    }


def compile_blueprint_cinema_directives(blueprint: Dict[str, Any], goal: str = "") -> Dict[str, Any]:
    """对整份 edit-blueprint.yaml 原地补充规范化的导演阐述与逐镜程序转译指令。"""
    if not isinstance(blueprint, dict):
        return blueprint
    blueprint["director_treatment"] = normalize_director_treatment(blueprint.get("director_treatment"), goal=goal)
    shots = (blueprint.get("assembly_plan") or {}).get("shots") or []
    for idx, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        compiled = compile_shot_cinema_grammar(shot, index=idx)
        shot["cinema_grammar"] = compiled["normalized_grammar"]
        shot["compiled_directives"] = {
            "optical_shell": compiled["optical_shell"],
            "camera_preset": compiled["camera_preset"],
            "audio_lead_sec": compiled["audio_lead_sec"],
            "translation_explain": compiled["translation_explain"],
        }
        if idx > 0 and not shot.get("transition_in"):
            shot["transition_in"] = compiled["transition_in"]
            shot["transition_duration_sec"] = compiled["transition_duration_sec"]
        ms = shot.get("motion_spec")
        if isinstance(ms, dict):
            props = ms.setdefault("props", {})
            if isinstance(props, dict):
                props["optical_shell"] = compiled["optical_shell"]
                props.setdefault("camera_preset", compiled["camera_preset"])
    return blueprint
