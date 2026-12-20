"""Scene JSON DSL 强契约定义与确定性参数校验器（零业务依赖，仅标准库）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from engine.contracts.paradigm_registry import VALID_PARADIGM_IDS, is_sharpness_protected_paradigm


VALID_STAGE_CONTAINERS = set(VALID_PARADIGM_IDS)

VALID_CAMERA_MOTIONS = {
    "spring_dolly_in",
    "orbit_reveal",
    "whip_pan",
    "match_cut",
    "macro_cursor_focus",
    "dolly_orbit",
}


@dataclass
class SceneDSL:
    """参数化声明式 3D/2D 场景规格（渲染降维核心契约）。"""

    schema_version: int = 1
    shot_id: str = ""
    beat_id: str = ""
    stage_container: str = "kinetic_headline"
    fx_style: str = "tech-cyber-telemetry"
    color_theme: str = "obsidian_neon_dark"
    camera_motion: str = "orbit_reveal"
    typography: Dict[str, Any] = field(default_factory=dict)
    overlay_layers: List[Dict[str, Any]] = field(default_factory=list)
    media_refs: List[str] = field(default_factory=list)
    timing: Dict[str, Any] = field(default_factory=dict)
    fx_preset: Dict[str, Any] = field(default_factory=dict)
    reserve_subtitle_zone: bool = True
    protect_sharpness: bool = False
    sfx_cues: List[Dict[str, Any]] = field(default_factory=list)
    raw_props: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_scene_dsl(dsl: Dict[str, Any]) -> List[str]:
    """在进入渲染器之前执行严格 Schema 与边界校验，返回全部错误列表（空列表表示通过）。"""
    errors: List[str] = []
    if not isinstance(dsl, dict):
        return ["SceneDSL 必须为字典对象"]

    shot_id = str(dsl.get("shot_id") or "").strip()
    if not shot_id:
        errors.append("缺少必填字段 `shot_id`")

    container = str(dsl.get("stage_container") or "").strip()
    if container not in VALID_STAGE_CONTAINERS:
        errors.append(f"非法的 `stage_container`: '{container}'（允许: {', '.join(sorted(VALID_STAGE_CONTAINERS))}）")

    cam = str(dsl.get("camera_motion") or "").strip()
    if cam not in VALID_CAMERA_MOTIONS:
        errors.append(f"非法的 `camera_motion`: '{cam}'（允许: {', '.join(sorted(VALID_CAMERA_MOTIONS))}）")

    fx_style = str(dsl.get("fx_style") or "").strip()
    if not fx_style:
        errors.append("缺少必填字段 `fx_style`")

    timing = dsl.get("timing")
    if not isinstance(timing, dict):
        errors.append("缺少必填对象 `timing`")
    else:
        try:
            dur = float(timing.get("duration_sec") or 0)
            if not (0.4 <= dur <= 60.0):
                errors.append(f"`timing.duration_sec` 超出允许范围 [0.4, 60.0]: {dur}")
        except (TypeError, ValueError):
            errors.append("`timing.duration_sec` 必须为数值")
        try:
            fps = float(timing.get("fps") or 0)
            if not (12.0 <= fps <= 120.0):
                errors.append(f"`timing.fps` 超出允许范围 [12, 120]: {fps}")
        except (TypeError, ValueError):
            errors.append("`timing.fps` 必须为数值")
        try:
            w = int(timing.get("width") or 0)
            h = int(timing.get("height") or 0)
            if w < 320 or h < 320 or w > 4096 or h > 4096:
                errors.append(f"`timing.width/height` 超出合法范围 [320, 4096]: {w}x{h}")
        except (TypeError, ValueError):
            errors.append("`timing.width/height` 必须为整数")

    media_refs = dsl.get("media_refs")
    if media_refs is not None and not isinstance(media_refs, list):
        errors.append("`media_refs` 必须为字符串列表")

    typography = dsl.get("typography")
    if typography is not None and not isinstance(typography, dict):
        errors.append("`typography` 必须为字典对象")

    overlay_layers = dsl.get("overlay_layers")
    if overlay_layers is not None and not isinstance(overlay_layers, list):
        errors.append("`overlay_layers` 必须为列表")

    return errors


def build_scene_dsl_from_shot(
    *,
    shot_id: str,
    beat_id: str,
    motion_spec: Dict[str, Any],
    fx_style: str,
    fx_preset: Dict[str, Any],
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    reserve_subtitle_zone: bool = True,
    media_http_urls: Optional[List[str]] = None,
) -> SceneDSL:
    """将蓝图中的 motion_spec 编译为标准化的 SceneDSL 对象。"""
    props = motion_spec.get("props") if isinstance(motion_spec.get("props"), dict) else {}
    raw_container = str(motion_spec.get("stage_container") or "kinetic_headline").strip().lower()
    container = raw_container if raw_container in VALID_STAGE_CONTAINERS else "kinetic_headline"

    raw_cam = str(motion_spec.get("camera_rig") or motion_spec.get("camera_motion") or "orbit_reveal").strip().lower()
    cam = raw_cam if raw_cam in VALID_CAMERA_MOTIONS else "orbit_reveal"

    refs: List[str] = list(media_http_urls or [])
    if not refs:
        if isinstance(props.get("screenshot_assets"), list):
            refs.extend(str(x).strip() for x in props["screenshot_assets"] if str(x).strip())
        elif props.get("screenshot_asset"):
            refs.append(str(props["screenshot_asset"]).strip())

    typography = {
        "headline": str(props.get("headline") or props.get("title") or shot_id),
        "subtext": str(props.get("subtext") or props.get("subtitle") or motion_spec.get("visual_metaphor") or ""),
        "hud_code": str(props.get("hud_code") or f"SHOT::{shot_id}"),
        "metric_value": props.get("metric_value"),
        "metric_suffix": props.get("metric_suffix"),
        "metric_label": props.get("metric_label"),
    }

    overlays: List[Dict[str, Any]] = []
    if motion_spec.get("visual_metaphor"):
        overlays.append({"kind": "metaphor_tag", "text": str(motion_spec["visual_metaphor"])[:80]})

    sfx_list = [c for c in (motion_spec.get("sfx_cues") or []) if isinstance(c, dict)]

    return SceneDSL(
        schema_version=1,
        shot_id=shot_id,
        beat_id=beat_id,
        stage_container=container,
        fx_style=fx_style or "tech-cyber-telemetry",
        color_theme=str(motion_spec.get("lookdev_preset") or "obsidian_neon_dark"),
        camera_motion=cam,
        typography=typography,
        overlay_layers=overlays,
        media_refs=refs,
        timing={
            "width": int(width),
            "height": int(height),
            "fps": float(fps),
            "duration_sec": round(float(duration_sec), 3),
        },
        fx_preset=fx_preset or {},
        reserve_subtitle_zone=bool(reserve_subtitle_zone),
        protect_sharpness=is_sharpness_protected_paradigm(container),
        sfx_cues=sfx_list,
        raw_props=dict(props),
    )
