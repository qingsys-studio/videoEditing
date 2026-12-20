"""L0 纯契约：WorldSpec v2.1 多舞台场景图、单段 cut_hash 增量缓存键与 LegacyShotAdapter（零外部依赖）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple
import hashlib
import json
import re


WORLD_SPEC_SCHEMA_VERSION = "2.1"

VALID_WORLD_MODES = ("fast_promo_track", "world_multicam")

VALID_LOOKDEV_PIPELINES = (
    "sharp_2d",
    "pixel_3d",
    "toon_anime",
    "blueprint_wireframe",
    "industrial_pbr",
)

VALID_ACTOR_TYPES = (
    "ui_sequence",
    "video_clip",
    "diagram_2d",
    "sprite_25d",
    "voxel_3d",
    "vrm_3d",
    "mesh_gltf",
)

VALID_OVERLAY_TRACK_TYPES = (
    "subtitle",
    "headline",
    "comic_panel",
    "anime_fx",
)

LOOKDEV_DEFAULT_PROFILE_RIGS: Dict[str, str] = {
    "sharp_2d": "Sharp2DRigProfile",
    "pixel_3d": "Pixel3DRigProfile",
    "toon_anime": "ToonAnimeRigProfile",
    "blueprint_wireframe": "BlueprintWireframeRigProfile",
    "industrial_pbr": "IndustrialStudioRig3D",
}

_ABS_PATH_PATTERN = re.compile(r"(?:^[a-zA-Z]:[\\/]|^\\\\|^/Users/|^/home/|^/var/)")
_STAGE_TO_PIPELINE_HINTS: Tuple[Tuple[str, str], ...] = (
    ("pixel", "pixel_3d"),
    ("voxel", "pixel_3d"),
    ("anime", "toon_anime"),
    ("comic", "toon_anime"),
    ("blueprint", "blueprint_wireframe"),
    ("cad", "blueprint_wireframe"),
    ("3d", "industrial_pbr"),
    ("globe", "industrial_pbr"),
)


@dataclass
class CanvasSpec:
    """顶层画布与帧率参数（纯函数渲染的必要输入）。"""

    width: int = 1920
    height: int = 1080
    fps: int = 30
    background: str = "#0B0F17"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AssetRef:
    """顶层内容寻址资源清单项（实体严禁裸写宿主机磁盘路径）。"""

    asset_id: str
    sha256: str
    relative_path: str
    kind: str = "image"  # image | video_clip | audio | gltf | hdri
    proxy_all_intra: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LookdevSpec:
    """单个独立舞台的着色与分辨率管线，支持跨管线混剪而不互相污染清晰度。"""

    pipeline: str = "sharp_2d"
    internal_resolution: List[int] = field(default_factory=lambda: [1920, 1080])
    profile_rig: str = "Sharp2DRigProfile"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EntityTransform:
    """三维/二维实体统一空间变换。"""

    pos: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    rot: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WorldEntity:
    """场景内持续存在并按时间演化的实体。"""

    id: str
    actor_type: str
    parent: Optional[str] = None
    transform: EntityTransform = field(default_factory=EntityTransform)
    props: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SimulationSpec:
    """实体时间演化参数（支持 8–12fps 动漫一拍二/一拍三抽帧，同时保持相机 30fps 平滑）。"""

    stepped_actor_fps: Optional[int] = None
    tracks: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WorldScene:
    """独立舞台：拥有独立 LookDev、实体树与演化轨道。"""

    id: str
    lookdev: LookdevSpec = field(default_factory=LookdevSpec)
    entities: List[WorldEntity] = field(default_factory=list)
    simulation: SimulationSpec = field(default_factory=SimulationSpec)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CameraCut:
    """导播切镜表项：声明引用的 scene_id、起止时间、机位与转场。"""

    cut_id: str
    scene_id: str
    t_start: float
    t_end: float
    target_entity: Optional[str] = None
    framing: str = "establishing_wide"
    trajectory: str = "static"
    transition_in: str = "none"
    anime_fx: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OverlayTrack:
    """全分辨率（1080P）顶层叠加轨道，不受底层 pixel_3d 低内部分辨率影响。"""

    track_type: str  # subtitle | headline | comic_panel | anime_fx
    t_start: float
    t_end: float
    style_id: str = "glass_pill"
    props: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WorldSpec:
    """WorldSpec v2.1 顶层冻结场景图契约。"""

    schema_version: str = WORLD_SPEC_SCHEMA_VERSION
    mode: str = "world_multicam"
    canvas: CanvasSpec = field(default_factory=CanvasSpec)
    timing_grid_ref: str = "timing-grid.json"
    assets: Dict[str, AssetRef] = field(default_factory=dict)
    scenes: List[WorldScene] = field(default_factory=list)
    cuts: List[CameraCut] = field(default_factory=list)
    overlay_tracks: List[OverlayTrack] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "mode": self.mode,
            "canvas": self.canvas.to_dict(),
            "timing_grid_ref": self.timing_grid_ref,
            "assets": {k: v.to_dict() for k, v in self.assets.items()},
            "scenes": [s.to_dict() for s in self.scenes],
            "cuts": [c.to_dict() for c in self.cuts],
            "overlay_tracks": [o.to_dict() for o in self.overlay_tracks],
            "metadata": dict(self.metadata),
        }


def _scan_abs_paths(value: Any, path_label: str, errors: List[str]) -> None:
    if isinstance(value, str):
        if _ABS_PATH_PATTERN.search(value.strip()):
            errors.append(f"{path_label} 严禁裸写宿主机绝对路径: {value}")
    elif isinstance(value, dict):
        for k, v in value.items():
            _scan_abs_paths(v, f"{path_label}.{k}", errors)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_abs_paths(item, f"{path_label}[{idx}]", errors)


def validate_world_spec(spec: WorldSpec) -> Tuple[bool, List[str]]:
    """严格校验 WorldSpec v2.1 合法性、跨引用完整性与零宿主机绝对路径红线。"""
    errors: List[str] = []
    if spec.schema_version != WORLD_SPEC_SCHEMA_VERSION:
        errors.append(f"schema_version 必须为 {WORLD_SPEC_SCHEMA_VERSION}，当前为 {spec.schema_version}")
    if spec.mode not in VALID_WORLD_MODES:
        errors.append(f"非法 mode: {spec.mode}")
    if spec.canvas.width <= 0 or spec.canvas.height <= 0 or spec.canvas.fps <= 0:
        errors.append("canvas.width / height / fps 必须为正整数")
    if not spec.scenes:
        errors.append("scenes 不能为空")
    if not spec.cuts:
        errors.append("cuts 不能为空")

    scene_ids: Dict[str, WorldScene] = {}
    for s in spec.scenes:
        if not s.id:
            errors.append("存在空 scene.id")
            continue
        if s.id in scene_ids:
            errors.append(f"重复的 scene.id: {s.id}")
        scene_ids[s.id] = s
        if s.lookdev.pipeline not in VALID_LOOKDEV_PIPELINES:
            errors.append(f"scene[{s.id}] 非法 lookdev.pipeline: {s.lookdev.pipeline}")
        res = s.lookdev.internal_resolution
        if not isinstance(res, list) or len(res) != 2 or res[0] <= 0 or res[1] <= 0:
            errors.append(f"scene[{s.id}] internal_resolution 必须为正整数 [w, h]")

        entity_ids = set()
        for ent in s.entities:
            if ent.actor_type not in VALID_ACTOR_TYPES:
                errors.append(f"scene[{s.id}].entity[{ent.id}] 非法 actor_type: {ent.actor_type}")
            if ent.id in entity_ids:
                errors.append(f"scene[{s.id}] 存在重复 entity.id: {ent.id}")
            entity_ids.add(ent.id)
            _scan_abs_paths(ent.props, f"scene[{s.id}].entity[{ent.id}].props", errors)
            refs = ent.props.get("asset_refs")
            if isinstance(refs, list):
                for ref_id in refs:
                    if str(ref_id) not in spec.assets:
                        errors.append(f"scene[{s.id}].entity[{ent.id}] 引用了未声明的 asset_id: {ref_id}")
            single_ref = ent.props.get("asset_ref")
            if single_ref and str(single_ref) not in spec.assets:
                errors.append(f"scene[{s.id}].entity[{ent.id}] 引用了未声明的 asset_ref: {single_ref}")

    for cut in spec.cuts:
        if cut.scene_id not in scene_ids:
            errors.append(f"cut[{cut.cut_id}] 引用了不存在的 scene_id: {cut.scene_id}")
        if cut.t_end <= cut.t_start:
            errors.append(f"cut[{cut.cut_id}] 时间区间非法: t_start={cut.t_start}, t_end={cut.t_end}")

    for idx, ov in enumerate(spec.overlay_tracks):
        if ov.track_type not in VALID_OVERLAY_TRACK_TYPES:
            errors.append(f"overlay_tracks[{idx}] 非法 track_type: {ov.track_type}")
        if ov.t_end <= ov.t_start:
            errors.append(f"overlay_tracks[{idx}] 时间区间非法: t_start={ov.t_start}, t_end={ov.t_end}")

    return (len(errors) == 0, errors)


def compute_cut_hash(
    spec: WorldSpec,
    cut_id: str,
    timing_slice: Optional[Dict[str, Any]] = None,
) -> str:
    """计算单段增量缓存键 cut_hash = sha256(scene + lookdev + cut + overlays + timing + assets_sha256)。"""
    cut = next((c for c in spec.cuts if c.cut_id == cut_id), None)
    if cut is None:
        raise ValueError(f"找不到 cut_id={cut_id}")
    scene = next((s for s in spec.scenes if s.id == cut.scene_id), None)
    if scene is None:
        raise ValueError(f"找不到 scene_id={cut.scene_id}")

    # 仅收集本 cut 时间窗口内有交集的顶层叠加轨
    overlapping_overlays = [
        o.to_dict()
        for o in spec.overlay_tracks
        if o.t_end > cut.t_start and o.t_start < cut.t_end
    ]

    # 仅收集本 scene 引用到的 asset sha256
    ref_ids = set()
    for ent in scene.entities:
        for r in ent.props.get("asset_refs") or []:
            ref_ids.add(str(r))
        if ent.props.get("asset_ref"):
            ref_ids.add(str(ent.props["asset_ref"]))
    referenced_assets = {
        aid: spec.assets[aid].sha256
        for aid in sorted(ref_ids)
        if aid in spec.assets
    }

    payload = {
        "schema_version": spec.schema_version,
        "canvas": spec.canvas.to_dict(),
        "scene_slice": scene.to_dict(),
        "cut_camera": cut.to_dict(),
        "overlay_slice": overlapping_overlays,
        "timing_slice": timing_slice or {},
        "referenced_assets_sha256": referenced_assets,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _infer_pipeline_from_legacy_stage(stage_name: str) -> str:
    lower = str(stage_name or "").lower()
    for token, pipeline in _STAGE_TO_PIPELINE_HINTS:
        if token in lower:
            return pipeline
    return "sharp_2d"


def legacy_blueprint_to_world_spec(
    blueprint: Dict[str, Any],
    *,
    assets_by_filename: Optional[Dict[str, Dict[str, Any]]] = None,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
) -> WorldSpec:
    """LegacyShotAdapter：将 v0.6.6 扁平 beats/shots 与 27 种积木平滑映射为 WorldSpec v2.1。"""
    lookup = assets_by_filename or {}
    assets: Dict[str, AssetRef] = {}
    scenes: List[WorldScene] = []
    cuts: List[CameraCut] = []
    overlays: List[OverlayTrack] = []

    raw_shots: List[Dict[str, Any]] = []
    if isinstance(blueprint.get("shots"), list):
        raw_shots = [s for s in blueprint["shots"] if isinstance(s, dict)]
    elif isinstance(blueprint.get("beats"), list):
        for beat in blueprint["beats"]:
            if isinstance(beat, dict) and isinstance(beat.get("shots"), list):
                raw_shots.extend(s for s in beat["shots"] if isinstance(s, dict))

    cursor = 0.0
    for idx, shot in enumerate(raw_shots, start=1):
        shot_id = str(shot.get("shot_id") or shot.get("id") or f"S{idx:02d}")
        dur = max(0.5, float(shot.get("duration_sec") or shot.get("duration") or 3.0))
        t_start = round(cursor, 4)
        t_end = round(cursor + dur, 4)
        cursor = t_end

        stage_name = str(shot.get("stage_container") or shot.get("stage") or "ROIRevealStage2D")
        pipeline = _infer_pipeline_from_legacy_stage(stage_name)
        rig = LOOKDEV_DEFAULT_PROFILE_RIGS.get(pipeline, "Sharp2DRigProfile")
        internal_res = [480, 270] if pipeline == "pixel_3d" else [width, height]

        asset_refs: List[str] = []
        media_items = shot.get("media_refs") or ([shot["media_file"]] if shot.get("media_file") else [])
        for m_idx, fname in enumerate(media_items):
            name_str = str(fname or "").strip()
            if not name_str:
                continue
            aid = f"asset_{shot_id.lower()}_{m_idx + 1}"
            meta = lookup.get(name_str) or {}
            digest = str(meta.get("sha256") or hashlib.sha256(name_str.encode("utf-8")).hexdigest())
            rel_path = str(meta.get("relative_path") or f"media/{name_str}")
            kind = "video_clip" if name_str.lower().endswith((".mp4", ".mov", ".mkv", ".webm")) else "image"
            assets[aid] = AssetRef(
                asset_id=aid,
                sha256=digest,
                relative_path=rel_path,
                kind=kind,
                proxy_all_intra=(kind == "video_clip"),
            )
            asset_refs.append(aid)

        actor_type = "voxel_3d" if pipeline == "pixel_3d" else ("mesh_gltf" if pipeline == "industrial_pbr" else "ui_sequence")
        scene_id = f"scene_legacy_{shot_id.lower()}"
        entity_id = f"actor_{shot_id.lower()}"
        scenes.append(
            WorldScene(
                id=scene_id,
                lookdev=LookdevSpec(pipeline=pipeline, internal_resolution=internal_res, profile_rig=rig),
                entities=[
                    WorldEntity(
                        id=entity_id,
                        actor_type=actor_type,
                        props={
                            "legacy_stage_container": stage_name,
                            "asset_refs": asset_refs,
                            "fx_style": str(shot.get("fx_style") or "auto"),
                        },
                    )
                ],
                simulation=SimulationSpec(stepped_actor_fps=12 if pipeline in ("pixel_3d", "toon_anime") else None),
            )
        )
        cuts.append(
            CameraCut(
                cut_id=shot_id,
                scene_id=scene_id,
                t_start=t_start,
                t_end=t_end,
                target_entity=entity_id,
                framing=str(shot.get("camera_motion") or "establishing_wide"),
                transition_in=str(shot.get("transition_in") or "none"),
            )
        )

        headline = str(shot.get("headline") or shot.get("title") or "").strip()
        if headline:
            overlays.append(
                OverlayTrack(
                    track_type="headline",
                    t_start=t_start,
                    t_end=t_end,
                    style_id=str(shot.get("subtitle_style") or "glass_pill"),
                    props={"text": headline},
                )
            )
        narration = str(shot.get("narration") or "").strip()
        if narration:
            overlays.append(
                OverlayTrack(
                    track_type="subtitle",
                    t_start=t_start,
                    t_end=t_end,
                    style_id=str(shot.get("subtitle_style") or "glass_pill"),
                    props={"text": narration},
                )
            )

    return WorldSpec(
        schema_version=WORLD_SPEC_SCHEMA_VERSION,
        mode="fast_promo_track",
        canvas=CanvasSpec(width=width, height=height, fps=fps),
        assets=assets,
        scenes=scenes,
        cuts=cuts,
        overlay_tracks=overlays,
        metadata={"adapted_from_legacy": True, "shot_count": len(cuts)},
    )
