"""独立流水线各阶段处理器框架。

优先复用现有 ``video-workflow/tools/`` 下的确定性 Python / PowerShell 工具；
对于尚未接入 LLM Planner 或纯 FFmpeg 装配器的阶段，提供清晰的扩展接口、
已有文件复用与 ``--dry-run`` 演练模式。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import json
import struct
import subprocess
import sys

import yaml

from engine.blueprint_planner import (
    generate_edit_blueprint,
    validate_edit_blueprint,
)
from engine.ffmpeg_assembler import (
    concat_video_timeline,
    ensure_ffmpeg_tools,
    mix_audio_tracks,
    prepare_normalized_shots,
    render_standalone_mp4,
)
from engine.llm_adapter import OpenAICompatibleAdapter, load_llm_config
from engine.motion_graphics_runner import run_motion_graphics_pass
from engine.tts_synthesizer import run_tts_and_timeline_align
from engine.state_machine import (
    PIPELINE_STAGES,
    STAGE_COMPLETED,
    STAGE_SKIPPED,
    PipelineContext,
    StageHandler,
    StageResult,
    utc_now_iso,
)
from engine.style_registry import resolve_style


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".mxf", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
SUBTITLE_EXTS = {".srt", ".ass", ".vtt", ".ttml"}
SCRIPT_EXTS = {".txt", ".md", ".docx"}


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"缺少必需的 YAML 文件: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"YAML 内容不是对象字典: {path}")
    return data


def _write_json(path: Path, data: Dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _write_yaml(path: Path, data: Dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return path


def _locate_tool(ctx: PipelineContext, filename: str) -> Optional[Path]:
    """优先查找目标工作区下的 tools/，回退到引擎内置 workflow_root/tools/。"""
    candidates = (
        ctx.workspace_root / "video-workflow" / "tools" / filename,
        ctx.workflow_root / "tools" / filename,
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def _locate_vocabulary(ctx: PipelineContext) -> Path:
    candidates = (
        ctx.workspace_root / "video-workflow" / "capabilities" / "logical-capability-vocabulary.yaml",
        ctx.workflow_root / "capabilities" / "logical-capability-vocabulary.yaml",
    )
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("未找到 L1 逻辑能力词表 logical-capability-vocabulary.yaml")


def _run_subprocess(cmd: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """执行子进程工具，非零退出码时抛出详细错误以触发 Fail Closed。"""
    proc = subprocess.run(
        list(cmd),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"外部工具执行失败 (exit={proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout.strip()}\nSTDERR:\n{proc.stderr.strip()}"
        )
    return proc


def _get_nested(data: Dict[str, Any], dotted_path: str) -> Any:
    cur: Any = data
    for key in dotted_path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _resolve_delivery_backend(brief: Dict[str, Any]) -> str:
    """解析当前生产使用的装配/渲染后端：ffmpeg | resolve。"""
    backend = str(_get_nested(brief, "delivery.backend") or "").strip().lower()
    if backend in ("ffmpeg", "resolve"):
        return backend
    if str(_get_nested(brief, "runtime.type") or "").strip().lower() == "ffmpeg":
        return "ffmpeg"
    return "resolve"


# ---------------------------------------------------------------------------
# Stage 0: Preflight
# ---------------------------------------------------------------------------
def handle_stage0_preflight(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """校验 Brief 必填字段、L2 风格存在性、媒体路径合法性，并在需要时探测准备契约。"""
    brief = _load_yaml(ctx.brief_path)
    required_fields = (
        "production.id",
        "editing.skill",
        "media.input",
        "media.output",
        "format.width",
        "format.height",
        "format.fps",
        "output.filename",
    )
    missing = [f for f in required_fields if _get_nested(brief, f) in (None, "")]
    if missing:
        raise ValueError(f"Brief 缺少必填字段: {', '.join(missing)}")

    style_id = str(_get_nested(brief, "editing.skill"))
    style_desc = resolve_style(
        style_id=style_id,
        workspace_root=ctx.workspace_root,
        workflow_root=ctx.workflow_root,
    )

    media_input = Path(str(_get_nested(brief, "media.input")))
    if not media_input.is_dir():
        raise FileNotFoundError(f"INPUT_PATH_NOT_FOUND: 输入素材目录不存在: {media_input}")

    media_output = Path(str(_get_nested(brief, "media.output")))
    media_output.mkdir(parents=True, exist_ok=True)

    backend = _resolve_delivery_backend(brief)
    prep_contract_result: Optional[str] = None
    if backend == "ffmpeg":
        # FFmpeg 可用性延迟到真正执行视频处理的 Stage 5 强制校验，避免阻塞纯规划阶段（Stage 0~4）
        prep_contract_result = "FFMPEG_STANDALONE_READY"
    else:
        prep_tool = _locate_tool(ctx, "invoke-production-preparation-contract.ps1")
        if not ctx.dry_run and prep_tool is not None and _get_nested(brief, "delivery.ready") is True:
            # 仅在 Resolve 后端、非 dry-run 且明确声明交付参数就绪时触发准备契约检查
            if _get_nested(brief, "delivery.subtitle_renderer_route") or not _get_nested(
                brief, "features.subtitles"
            ):
                _run_subprocess(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(prep_tool),
                        "-WorkspaceRoot",
                        str(ctx.workspace_root),
                    ],
                    cwd=ctx.workspace_root,
                )
                prep_contract_result = "INVOKED_PASS"

    report_path = _write_json(
        ctx.production_dir / "preflight-report.json",
        {
            "checked_at": utc_now_iso(),
            "production_id": _get_nested(brief, "production.id"),
            "style_id": style_desc.style_id,
            "style_source_kind": style_desc.source_kind,
            "style_root": str(style_desc.root_dir),
            "backend": backend,
            "media_input": str(media_input.resolve()),
            "media_output": str(media_output.resolve()),
            "dry_run": ctx.dry_run,
            "preparation_contract": prep_contract_result or "DEFERRED_OR_DRY_RUN",
            "verdict": "PASS",
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"Preflight 通过（风格: {style_desc.style_id}, 后端: {backend}, 来源: {style_desc.source_kind}）",
        artifacts=[str(report_path)],
        details={"style_source_kind": style_desc.source_kind, "backend": backend},
    )


# ---------------------------------------------------------------------------
# Stage 1: Media Audit (只读扫描 + manifest/同名txt + 可选多模态视觉识意)
# ---------------------------------------------------------------------------
def _load_media_manifest_map(media_input: Path) -> Dict[str, str]:
    """读取 media/ 目录下的 media-manifest.yaml（若存在），返回 filename -> description 映射。"""
    manifest_path = media_input / "media-manifest.yaml"
    if not manifest_path.is_file():
        return {}
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(raw, dict):
        return {}
    mapping: Dict[str, str] = {}
    source_dict = raw.get("assets") if isinstance(raw.get("assets"), dict) else raw
    for k, v in source_dict.items():
        if isinstance(v, str) and v.strip():
            mapping[str(k).strip()] = v.strip()
        elif isinstance(v, dict) and v.get("description"):
            mapping[str(k).strip()] = str(v["description"]).strip()
    return mapping


def probe_visual_dimensions(path: Path) -> Optional[Tuple[int, int]]:
    """探测图片或视频的真实分辨率 (width, height)；优先零依赖解析图片头，必要时回退 ffprobe。"""
    if not path.is_file():
        return None
    ext = path.suffix.lower()
    if ext == ".png":
        try:
            with path.open("rb") as fh:
                hdr = fh.read(24)
            if len(hdr) >= 24 and hdr[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", hdr[16:24])
                if w > 0 and h > 0:
                    return int(w), int(h)
        except OSError:
            pass
    elif ext in (".jpg", ".jpeg"):
        try:
            with path.open("rb") as fh:
                data = fh.read(65536)
            if data[:2] == b"\xff\xd8":
                idx = 2
                n = len(data)
                while idx + 4 < n:
                    if data[idx] != 0xFF:
                        idx += 1
                        continue
                    marker = data[idx + 1]
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3) and idx + 9 <= n:
                        h, w = struct.unpack(">HH", data[idx + 5 : idx + 9])
                        if w > 0 and h > 0:
                            return int(w), int(h)
                        break
                    if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                        idx += 2
                        continue
                    seg_len = struct.unpack(">H", data[idx + 2 : idx + 4])[0]
                    if seg_len < 2:
                        break
                    idx += 2 + seg_len
        except (OSError, struct.error):
            pass
    elif ext == ".gif":
        try:
            with path.open("rb") as fh:
                hdr = fh.read(10)
            if len(hdr) >= 10 and hdr[:6] in (b"GIF87a", b"GIF89a"):
                w, h = struct.unpack("<HH", hdr[6:10])
                if w > 0 and h > 0:
                    return int(w), int(h)
        except OSError:
            pass
    elif ext == ".bmp":
        try:
            with path.open("rb") as fh:
                hdr = fh.read(26)
            if len(hdr) >= 26 and hdr[:2] == b"BM":
                w, h = struct.unpack("<ii", hdr[18:26])
                if w > 0 and abs(h) > 0:
                    return int(w), abs(int(h))
        except OSError:
            pass

    # 视频或其它图片格式回退 ffprobe
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            payload = json.loads(proc.stdout)
            streams = payload.get("streams") or []
            if streams:
                w = int(streams[0].get("width") or 0)
                h = int(streams[0].get("height") or 0)
                if w > 0 and h > 0:
                    return w, h
    except Exception:  # noqa: BLE001
        return None
    return None


def detect_media_aspect_recommendation(media_dir: Path) -> Dict[str, Any]:
    """扫描媒体目录内全部有效图片与视频的分辨率，按多数原则决策 16:9 或 9:16。"""
    landscape = 0
    portrait = 0
    square = 0
    probed = 0
    if media_dir.is_dir():
        for entry in sorted(media_dir.rglob("*")):
            if not entry.is_file():
                continue
            if entry.suffix.lower() not in (VIDEO_EXTS | IMAGE_EXTS):
                continue
            dims = probe_visual_dimensions(entry)
            if dims is None:
                continue
            w, h = dims
            probed += 1
            if w > h:
                landscape += 1
            elif h > w:
                portrait += 1
            else:
                square += 1

    if landscape > portrait:
        return {
            "recommended_aspect": "16:9",
            "orientation": "horizontal",
            "width": 1920,
            "height": 1080,
            "probed_visual_count": probed,
            "landscape_count": landscape,
            "portrait_count": portrait,
            "square_count": square,
            "reason": f"宽屏素材占多数 (landscape={landscape}, portrait={portrait}, square={square})",
        }
    return {
        "recommended_aspect": "9:16",
        "orientation": "vertical",
        "width": 1080,
        "height": 1920,
        "probed_visual_count": probed,
        "landscape_count": landscape,
        "portrait_count": portrait,
        "square_count": square,
        "reason": f"竖屏或默认比例 (landscape={landscape}, portrait={portrait}, square={square})",
    }


def _try_vision_describe_asset(
    adapter: OpenAICompatibleAdapter,
    entry: Path,
    category: str,
    tmp_dir: Path,
) -> Optional[str]:
    """对图片直接调用视觉模型；对视频先抽首秒关键帧再识意。"""
    try:
        if category == "image":
            return adapter.describe_image(entry)
        if category == "video":
            tmp_dir.mkdir(parents=True, exist_ok=True)
            frame_png = tmp_dir / f"audit_frame_{entry.stem}.png"
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-ss",
                    "0.5",
                    "-i",
                    str(entry),
                    "-frames:v",
                    "1",
                    str(frame_png),
                ],
                capture_output=True,
                check=False,
            )
            if proc.returncode == 0 and frame_png.is_file():
                return adapter.describe_image(frame_png)
    except Exception:  # noqa: BLE001 - 单文件视觉识意失败不阻塞主审计
        return None
    return None


def handle_stage1_media_audit(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """对输入素材目录执行只读资产审计，支持 manifest/同名 txt 与视觉 LLM 识意。"""
    brief = _load_yaml(ctx.brief_path)
    media_input = Path(str(_get_nested(brief, "media.input"))).resolve()
    if not media_input.is_dir():
        raise FileNotFoundError(f"输入素材目录不可读: {media_input}")

    manifest_map = _load_media_manifest_map(media_input)

    # 仅在非 dry-run 且配置了可用 LLM 时启用多模态视觉识意
    vision_adapter: Optional[OpenAICompatibleAdapter] = None
    if not ctx.dry_run:
        llm_cfg = load_llm_config(workspace_root=ctx.workspace_root, workflow_root=ctx.workflow_root)
        if llm_cfg.api_key or ctx.options.get("vision_mock_provider"):
            vision_adapter = OpenAICompatibleAdapter(
                config=llm_cfg,
                mock_response_provider=ctx.options.get("vision_mock_provider"),
            )

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "video": [],
        "image": [],
        "audio": [],
        "subtitle": [],
        "script": [],
        "other": [],
    }
    vision_annotated = 0
    tmp_frame_dir = ctx.production_dir / "_audit_frames"

    for entry in sorted(media_input.rglob("*")):
        if not entry.is_file():
            continue
        if entry.name.lower() == "media-manifest.yaml":
            continue
        ext = entry.suffix.lower()
        rel = str(entry.relative_to(media_input)).replace("\\", "/")

        # 检查是否为某张图片/视频的同名 .txt 说明文件（不单独作为 script 混淆）
        if ext == ".txt":
            paired_visual = any(
                (entry.with_suffix(vext)).is_file() for vext in (VIDEO_EXTS | IMAGE_EXTS)
            )
            if paired_visual:
                continue

        item: Dict[str, Any] = {
            "filename": entry.name,
            "relative_path": rel,
            "absolute_path": str(entry),
            "extension": ext,
            "size_bytes": entry.stat().st_size,
        }

        if ext in VIDEO_EXTS:
            cat = "video"
        elif ext in IMAGE_EXTS:
            cat = "image"
        elif ext in AUDIO_EXTS:
            cat = "audio"
        elif ext in SUBTITLE_EXTS:
            cat = "subtitle"
        elif ext in SCRIPT_EXTS:
            cat = "script"
        else:
            cat = "other"

        if cat in ("video", "image"):
            dims = probe_visual_dimensions(entry)
            if dims is not None:
                w, h = dims
                item["width"] = w
                item["height"] = h
                item["aspect_ratio"] = round(w / max(1, h), 4)
                item["orientation"] = "landscape" if w > h else ("portrait" if h > w else "square")

            desc = manifest_map.get(rel) or manifest_map.get(entry.name) or ""
            desc_source = "media-manifest.yaml" if desc else ""
            if not desc:
                sidecar_txt = entry.with_suffix(".txt")
                if sidecar_txt.is_file():
                    desc = sidecar_txt.read_text(encoding="utf-8", errors="replace").strip()
                    desc_source = f"sidecar:{sidecar_txt.name}"
            if not desc and vision_adapter is not None:
                vdesc = _try_vision_describe_asset(vision_adapter, entry, cat, tmp_frame_dir)
                if vdesc:
                    desc = vdesc
                    desc_source = "vision_llm"
                    vision_annotated += 1
            if desc:
                item["semantic_description"] = desc
                item["description_source"] = desc_source

        buckets[cat].append(item)

    counts = {k: len(v) for k, v in buckets.items()}

    # 汇总素材自适应横竖屏决策，并在 brief.format.aspect_mode == "auto" 时同步回写 brief.yaml
    landscape_n = sum(1 for c in ("video", "image") for it in buckets[c] if it.get("orientation") == "landscape")
    portrait_n = sum(1 for c in ("video", "image") for it in buckets[c] if it.get("orientation") == "portrait")
    square_n = sum(1 for c in ("video", "image") for it in buckets[c] if it.get("orientation") == "square")
    if landscape_n > portrait_n:
        aspect_rec = {
            "recommended_aspect": "16:9",
            "orientation": "horizontal",
            "width": 1920,
            "height": 1080,
            "landscape_count": landscape_n,
            "portrait_count": portrait_n,
            "square_count": square_n,
            "reason": f"宽屏素材占多数 (landscape={landscape_n}, portrait={portrait_n}, square={square_n})",
        }
    else:
        aspect_rec = {
            "recommended_aspect": "9:16",
            "orientation": "vertical",
            "width": 1080,
            "height": 1920,
            "landscape_count": landscape_n,
            "portrait_count": portrait_n,
            "square_count": square_n,
            "reason": f"竖屏或默认比例 (landscape={landscape_n}, portrait={portrait_n}, square={square_n})",
        }

    fmt_cfg = brief.setdefault("format", {})
    if str(fmt_cfg.get("aspect_mode") or "").strip().lower() == "auto":
        fmt_cfg["orientation"] = aspect_rec["orientation"]
        fmt_cfg["width"] = aspect_rec["width"]
        fmt_cfg["height"] = aspect_rec["height"]
        fmt_cfg["aspect_decision_reason"] = aspect_rec["reason"]
        ctx.brief_path.write_text(
            yaml.safe_dump(brief, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

    audit_path = _write_json(
        ctx.production_dir / "media-audit.json",
        {
            "audited_at": utc_now_iso(),
            "media_input": str(media_input),
            "counts": counts,
            "vision_annotated_count": vision_annotated,
            "aspect_recommendation": aspect_rec,
            "assets": buckets,
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"素材审计完成: video={counts['video']}, image={counts['image']}, "
            f"audio={counts['audio']}, script={counts['script']}, "
            f"aspect={aspect_rec['recommended_aspect']}, vision_described={vision_annotated}"
        ),
        artifacts=[str(audit_path)],
        details={
            "counts": counts,
            "vision_annotated_count": vision_annotated,
            "aspect_recommendation": aspect_rec,
        },
    )


# ---------------------------------------------------------------------------
# Stage 2: Edit Blueprint (定点 LLM 规划器 / 已有 Blueprint 校验复用 / dry-run 占位)
# ---------------------------------------------------------------------------
def handle_stage2_blueprint(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """dry-run 模式下快速生成/复用占位蓝图；正常模式下调用 blueprint_planner 生成并校验蓝图。"""
    brief = _load_yaml(ctx.brief_path)
    blueprint_path = ctx.production_dir / "edit-blueprint.yaml"
    regenerate = bool(ctx.options.get("regenerate_blueprint", False))

    if blueprint_path.is_file() and not regenerate:
        bp = _load_yaml(blueprint_path)
        beats = bp.get("beats") or []
        shots = (_get_nested(bp, "assembly_plan.shots") or [])
        if not ctx.dry_run:
            audit_file = ctx.production_dir / "media-audit.json"
            if audit_file.is_file():
                media_audit = json.loads(audit_file.read_text(encoding="utf-8"))
                val_errors = validate_edit_blueprint(bp, brief=brief, media_audit=media_audit)
                if val_errors:
                    raise ValueError(
                        "工作区已有 edit-blueprint.yaml 未通过强校验: " + "; ".join(val_errors)
                    )
        return StageResult(
            status=STAGE_COMPLETED,
            summary=f"复用工作区已有 edit-blueprint.yaml（beats={len(beats)}, shots={len(shots)}）",
            artifacts=[str(blueprint_path)],
            details={
                "mode": "existing_blueprint",
                "beat_count": len(beats),
                "shot_count": len(shots),
            },
        )

    if not ctx.dry_run:
        plan_res = generate_edit_blueprint(
            workspace_root=ctx.workspace_root,
            workflow_root=ctx.workflow_root,
            llm_client=ctx.options.get("llm_client"),
            mock_response_provider=ctx.options.get("mock_response_provider"),
            max_retries=ctx.options.get("max_retries"),
        )
        beats = plan_res.blueprint.get("beats") or []
        shots = (_get_nested(plan_res.blueprint, "assembly_plan.shots") or [])
        return StageResult(
            status=STAGE_COMPLETED,
            summary=(
                f"LLM 分镜蓝图生成成功（model={plan_res.model}, retries={plan_res.retries}, "
                f"beats={len(beats)}, shots={len(shots)}）"
            ),
            artifacts=[str(plan_res.blueprint_path)],
            details={
                "mode": "llm_planner",
                "model": plan_res.model,
                "attempts": plan_res.attempts,
                "retries": plan_res.retries,
                "used_mock": plan_res.used_mock,
                "beat_count": len(beats),
                "shot_count": len(shots),
            },
        )

    audit_file = ctx.production_dir / "media-audit.json"
    audit_data = (
        json.loads(audit_file.read_text(encoding="utf-8"))
        if audit_file.is_file()
        else {"assets": {"video": []}}
    )
    video_assets = (audit_data.get("assets") or {}).get("video") or []
    first_video = video_assets[0]["filename"] if video_assets else "placeholder-clip.mp4"

    placeholder_bp: Dict[str, Any] = {
        "version": 1,
        "production_id": _get_nested(brief, "production.id"),
        "style": {"skill": _get_nested(brief, "editing.skill")},
        "author_intent": {
            "global": _get_nested(brief, "content.author_intent.global"),
            "local": _get_nested(brief, "content.author_intent.local") or [],
        },
        "review_before_edit": bool(_get_nested(brief, "production_options.review_before_edit")),
        "planner_mode": "dry_run_placeholder",
        "beats": [
            {
                "beat_id": "B01",
                "narrative_function": "ESTABLISH",
                "source_content_range": "0.0-4.0",
                "visual_intent": "Dry-run placeholder establish shot",
                "pacing": "medium",
                "sound_music_intent": "narration dominant",
                "subtitle_graphics_intent": "standard caption",
                "capability_requirements": {
                    "required": ["visual.select_asset", "visual.reframe.static", "edit.cut"],
                    "preferred": ["visual.motion.push_in"],
                    "optional": [],
                },
            }
        ],
        "capability_requirements": {},
        "assembly_plan": {
            "shots": [
                {
                    "shot_id": "B01-S01",
                    "beat_id": "B01",
                    "shot_kind": "footage",
                    "source_asset": first_video,
                    "source_range": {"in_sec": 0.0, "out_sec": 4.0},
                    "timeline_duration_sec": 4.0,
                    "reframe": {"required": True, "applied": False, "scale": None, "position": {"x": 0, "y": 0}},
                    "pacing_exempt": False,
                    "editorial_reason": None,
                }
            ]
        },
        "notes": "Generated by standalone engine dry-run placeholder.",
    }
    _write_yaml(blueprint_path, placeholder_bp)
    return StageResult(
        status=STAGE_COMPLETED,
        summary="Dry-run 生成占位 edit-blueprint.yaml（跳过 LLM 调用）",
        artifacts=[str(blueprint_path)],
        details={"mode": "dry_run_placeholder", "beat_count": 1, "shot_count": 1},
    )


# ---------------------------------------------------------------------------
# Stage 2.5: TTS Synthesis & Timeline Alignment (口播配音 + 反向校准时长 + 权威字幕)
# ---------------------------------------------------------------------------
def handle_stage2_5_tts_align(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """若蓝图包含 narration_text 且非 dry-run，自动合成神经语音、反向校准时长并产出权威字幕。"""
    if ctx.dry_run:
        return StageResult(
            status=STAGE_SKIPPED,
            summary="Dry-run 模式跳过 TTS 语音合成与时间轴校准",
            artifacts=[],
            details={"dry_run": True},
        )

    brief = _load_yaml(ctx.brief_path)
    bp_path = ctx.production_dir / "edit-blueprint.yaml"
    if not bp_path.is_file():
        return StageResult(status=STAGE_SKIPPED, summary="未找到 edit-blueprint.yaml，跳过 TTS 对齐")

    bp = _load_yaml(bp_path)
    tts_res = run_tts_and_timeline_align(
        workspace_root=ctx.workspace_root,
        brief=brief,
        blueprint=bp,
    )
    if tts_res is None:
        return StageResult(
            status=STAGE_SKIPPED,
            summary="蓝图无 narration_text 或已绑定 Frozen 人工旁白，跳过自动 TTS",
            artifacts=[],
        )

    artifacts = [str(tts_res.canonical_cues_path), str(tts_res.blueprint_path)]
    if tts_res.narration_wav_path.is_file():
        artifacts.insert(0, str(tts_res.narration_wav_path))
    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"TTS 配音与时间轴对齐完成（engine={tts_res.engine_used}, "
            f"beats={len(tts_res.segments)}, 总时长={tts_res.total_duration_sec}s）"
        ),
        artifacts=artifacts,
        details={
            "engine_used": tts_res.engine_used,
            "voiced_beats": len(tts_res.segments),
            "total_duration_sec": tts_res.total_duration_sec,
        },
    )


# ---------------------------------------------------------------------------
# Stage 3: Capability Resolution (确定性 L2 Policy × L1 Vocabulary 解析)
# ---------------------------------------------------------------------------
def handle_stage3_capability_resolution(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """根据 L2 capability-policy.yaml 与 L1 词表，确定性产出 capability-resolution.yaml。"""
    brief = _load_yaml(ctx.brief_path)
    style_id = str(_get_nested(brief, "editing.skill"))
    style_desc = resolve_style(
        style_id=style_id,
        workspace_root=ctx.workspace_root,
        workflow_root=ctx.workflow_root,
    )
    vocab_doc = _load_yaml(_locate_vocabulary(ctx))
    vocab_map = vocab_doc.get("vocabulary") or {}
    policy_doc = style_desc.capability_policy

    resolution: Dict[str, Any] = {}
    coverage = {
        "unit": "logical_capability_id",
        "required_total": 0,
        "required_verified": 0,
        "required_unresolved": 0,
        "preferred_total": 0,
        "preferred_verified": 0,
        "preferred_fallback_capable": 0,
        "preferred_unresolved": 0,
        "optional_total": 0,
        "optional_verified": 0,
    }
    degradation_occurred = False
    blocked_ids: List[str] = []

    for section_key, section_val in policy_doc.items():
        if section_key in ("schema_version", "style_id") or not isinstance(section_val, dict):
            continue
        for _group_key, group_val in section_val.items():
            if not isinstance(group_val, dict):
                continue
            fallbacks = group_val.get("fallback") or {}
            for req_level in ("required", "preferred", "optional"):
                cap_ids = group_val.get(req_level) or []
                for cap_id in cap_ids:
                    if cap_id in resolution:
                        continue
                    l1_entry = vocab_map.get(cap_id) or {}
                    l1_status = str(l1_entry.get("status", "UNKNOWN"))

                    if req_level == "required":
                        coverage["required_total"] += 1
                    elif req_level == "preferred":
                        coverage["preferred_total"] += 1
                    else:
                        coverage["optional_total"] += 1

                    if l1_status == "VERIFIED":
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "SELECTED",
                            "selected_capability": cap_id,
                            "fallback_used": False,
                        }
                        if req_level == "required":
                            coverage["required_verified"] += 1
                        elif req_level == "preferred":
                            coverage["preferred_verified"] += 1
                        else:
                            coverage["optional_verified"] += 1
                        continue

                    # 尝试 L2 定义的 fallback 链
                    fb_candidates = fallbacks.get(cap_id) or []
                    chosen_fb = None
                    for fb in fb_candidates:
                        target_id = fb.get("target") if isinstance(fb, dict) else None
                        if target_id and str((vocab_map.get(target_id) or {}).get("status")) == "VERIFIED":
                            chosen_fb = fb
                            break

                    if chosen_fb is not None:
                        degradation_occurred = True
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "FALLBACK",
                            "selected_capability": chosen_fb["target"],
                            "fallback_used": True,
                            "effect_preservation": chosen_fb.get("effect_preservation", "partial"),
                            "degradation_level": chosen_fb.get("degradation_level", "medium"),
                            "style_impact": chosen_fb.get("style_impact", ""),
                            "reason": chosen_fb.get("reason", ""),
                        }
                        if req_level == "preferred":
                            coverage["preferred_fallback_capable"] += 1
                    elif req_level == "optional":
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "OMITTED",
                            "selected_capability": None,
                            "fallback_used": False,
                        }
                    elif req_level == "preferred":
                        coverage["preferred_unresolved"] += 1
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "OMITTED",
                            "selected_capability": None,
                            "fallback_used": False,
                            "reason": "PREFERRED 能力未 VERIFIED 且无可用 fallback",
                        }
                    else:
                        coverage["required_unresolved"] += 1
                        blocked_ids.append(cap_id)
                        resolution[cap_id] = {
                            "requested_as": req_level,
                            "l1_status": l1_status,
                            "status": "BLOCKED",
                            "selected_capability": None,
                            "fallback_used": False,
                        }

    backend = _resolve_delivery_backend(brief)
    res_path = _write_yaml(
        ctx.production_dir / "capability-resolution.yaml",
        {
            "schema_version": 1,
            "production_id": _get_nested(brief, "production.id"),
            "style_id": style_id,
            "execution_backend": backend,
            "requires_davinci_resolve": backend != "ffmpeg",
            "resolution": resolution,
            "degradation": {
                "occurred": degradation_occurred,
                "acceptable": len(blocked_ids) == 0,
                "style_impact": "degraded_via_policy_fallback" if degradation_occurred else "none",
            },
            "coverage": coverage,
        },
    )

    if blocked_ids:
        raise RuntimeError(f"CAPABILITY_RESOLUTION_BLOCKED: 缺少必需能力: {', '.join(blocked_ids)}")

    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"能力解析完成 (backend={backend}): required={coverage['required_verified']}/{coverage['required_total']}, "
            f"preferred_verified={coverage['preferred_verified']}, fallback={coverage['preferred_fallback_capable']}"
        ),
        artifacts=[str(res_path)],
        details={"coverage": coverage, "execution_backend": backend},
    )


# ---------------------------------------------------------------------------
# Stage 4: Execution Plan
# ---------------------------------------------------------------------------
def handle_stage4_execution_plan(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """汇总 Brief、Blueprint 与 Capability Resolution 生成执行计划，并在适用时编译终片渲染契约。"""
    brief = _load_yaml(ctx.brief_path)
    blueprint = _load_yaml(ctx.production_dir / "edit-blueprint.yaml")
    cap_res = _load_yaml(ctx.production_dir / "capability-resolution.yaml")

    backend = _resolve_delivery_backend(brief)
    artifacts: List[str] = []
    contract_tool = _locate_tool(ctx, "build-final-render-contract-from-brief.py")
    contract_path = ctx.production_dir / "final-render-contract.json"
    contract_built = False

    if (
        backend != "ffmpeg"
        and not ctx.dry_run
        and contract_tool is not None
        and _get_nested(brief, "delivery.ready") is True
        and (
            _get_nested(brief, "delivery.subtitle_renderer_route")
            or not _get_nested(brief, "features.subtitles")
        )
    ):
        _run_subprocess(
            [
                sys.executable,
                str(contract_tool),
                "--brief",
                str(ctx.brief_path),
                "--workspace-root",
                str(ctx.workspace_root),
                "--out",
                str(contract_path),
            ],
            cwd=ctx.workspace_root,
        )
        if contract_path.is_file():
            artifacts.append(str(contract_path))
            contract_built = True

    shots = (_get_nested(blueprint, "assembly_plan.shots") or [])
    plan_path = _write_json(
        ctx.production_dir / "execution-plan.json",
        {
            "generated_at": utc_now_iso(),
            "production_id": _get_nested(brief, "production.id"),
            "style_id": _get_nested(brief, "editing.skill"),
            "execution_backend": backend,
            "format": brief.get("format", {}),
            "output": brief.get("output", {}),
            "shot_count": len(shots),
            "degradation": cap_res.get("degradation", {}),
            "final_render_contract_built": contract_built,
            "dry_run": ctx.dry_run,
        },
    )
    artifacts.insert(0, str(plan_path))
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"执行计划已生成（backend={backend}, shots={len(shots)}, contract_built={contract_built}）",
        artifacts=artifacts,
        details={"execution_backend": backend, "shot_count": len(shots), "contract_built": contract_built},
    )


# ---------------------------------------------------------------------------
# Stage 4.5: Motion Graphics (增量缓存渲染调度与音效汇总)
# ---------------------------------------------------------------------------
def handle_stage4_5_motion_graphics(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """扫描 motion_graphic 镜头，执行增量 SHA256 缓存渲染/外部 CLI 调度与 sfx-cues 汇总。"""
    brief = _load_yaml(ctx.brief_path)
    bp_path = ctx.production_dir / "edit-blueprint.yaml"
    bp = _load_yaml(bp_path) if bp_path.is_file() else {}
    mg_shots = [
        shot
        for shot in (_get_nested(bp, "assembly_plan.shots") or [])
        if isinstance(shot, dict) and shot.get("shot_kind") == "motion_graphic"
    ]

    backend = _resolve_delivery_backend(brief)
    graphics_enabled = bool(_get_nested(brief, "features.graphics"))
    if not mg_shots or (not graphics_enabled and backend != "ffmpeg"):
        return StageResult(
            status=STAGE_SKIPPED,
            summary="无程序化动画镜头或未启用 features.graphics，默认跳过",
            artifacts=[],
            details={"graphics_enabled": graphics_enabled, "motion_graphic_shots": len(mg_shots)},
        )

    mg_res = run_motion_graphics_pass(
        workspace_root=ctx.workspace_root,
        workflow_root=ctx.workflow_root,
        brief=brief,
        blueprint=bp,
        dry_run=ctx.dry_run,
        studio_config=ctx.options.get("motion_studio_config"),
    )
    artifacts = [str(mg_res.manifest_path)]
    if mg_res.sfx_cues_path and mg_res.sfx_cues_path.is_file():
        artifacts.append(str(mg_res.sfx_cues_path))
    if not ctx.dry_run:
        for rec in mg_res.records:
            if rec.clip_path.is_file():
                artifacts.append(str(rec.clip_path))

    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"程序化动画调度完成（shots={len(mg_res.records)}, rendered={mg_res.rendered_count}, "
            f"cache_hits={mg_res.cache_hits}, external_cli={mg_res.external_cli_used}, sfx={mg_res.total_sfx_cues}）"
        ),
        artifacts=artifacts,
        details={
            "motion_graphic_shots": len(mg_res.records),
            "rendered_count": mg_res.rendered_count,
            "cache_hits": mg_res.cache_hits,
            "external_cli_used": mg_res.external_cli_used,
            "total_sfx_cues": mg_res.total_sfx_cues,
        },
    )


# ---------------------------------------------------------------------------
# Stage 5: Assembly (纯 FFmpeg 标准化预处理 + 拼接 / Resolve 装配 QA)
# ---------------------------------------------------------------------------
def handle_stage5_assembly(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """ffmpeg 后端执行单镜标准化与时间轴拼接；resolve 后端复用装配 QA 修复循环。"""
    brief = _load_yaml(ctx.brief_path)
    backend = _resolve_delivery_backend(brief)
    bp_path = ctx.production_dir / "edit-blueprint.yaml"
    bp = _load_yaml(bp_path)
    shots = _get_nested(bp, "assembly_plan.shots") or []
    artifacts: List[str] = []

    if backend == "ffmpeg" and not ctx.dry_run:
        work_dir = ctx.production_dir / "_ffmpeg_work"
        fps = float(_get_nested(brief, "format.fps") or 30)
        prepared = prepare_normalized_shots(
            workspace_root=ctx.workspace_root,
            brief=brief,
            blueprint=bp,
            work_dir=work_dir,
            dry_run=False,
        )
        video_timeline_path = work_dir / "video_timeline.mp4"
        expected_dur = concat_video_timeline(prepared, video_timeline_path, fps=fps)

        report_path = _write_json(
            ctx.production_dir / "assembly-report.json",
            {
                "executed_at": utc_now_iso(),
                "assembly_backend": "ffmpeg_standalone",
                "shot_count": len(prepared),
                "expected_duration_sec": expected_dur,
                "video_timeline_path": str(video_timeline_path),
                "shots": [
                    {
                        "shot_id": s.shot_id,
                        "beat_id": s.beat_id,
                        "shot_kind": s.shot_kind,
                        "duration_sec": s.duration_sec,
                        "transition_in": s.transition_in,
                        "motion_placeholder_used": s.motion_placeholder_used,
                        "clip_path": str(s.clip_path),
                    }
                    for s in prepared
                ],
                "dry_run": False,
            },
        )
        artifacts.extend([str(report_path), str(video_timeline_path)])
        return StageResult(
            status=STAGE_COMPLETED,
            summary=f"FFmpeg 独立装配完成（shots={len(prepared)}, 时长={expected_dur}s）",
            artifacts=artifacts,
            details={
                "assembly_backend": "ffmpeg_standalone",
                "shot_count": len(prepared),
                "expected_duration_sec": expected_dur,
            },
        )

    qa_loop_tool = _locate_tool(ctx, "assembly-qa-repair-loop.py")
    qa_report_path = ctx.production_dir / "assembly-qa-loop-report.json"
    qa_invoked = False

    if qa_loop_tool is not None and shots and not ctx.dry_run:
        _run_subprocess(
            [
                sys.executable,
                str(qa_loop_tool),
                "--blueprint",
                str(bp_path),
                "--out",
                str(qa_report_path),
            ],
            cwd=ctx.workspace_root,
        )
        if qa_report_path.is_file():
            artifacts.append(str(qa_report_path))
            qa_invoked = True

    report_path = _write_json(
        ctx.production_dir / "assembly-report.json",
        {
            "executed_at": utc_now_iso(),
            "shot_count": len(shots),
            "assembly_qa_loop_invoked": qa_invoked,
            "assembly_backend": "dry_run_stub" if ctx.dry_run else "external_nle_pending",
            "dry_run": ctx.dry_run,
        },
    )
    artifacts.insert(0, str(report_path))
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"装配阶段完成（shots={len(shots)}, qa_loop={qa_invoked}, dry_run={ctx.dry_run}）",
        artifacts=artifacts,
        details={"shot_count": len(shots), "qa_loop_invoked": qa_invoked},
    )


# ---------------------------------------------------------------------------
# Stage 6: Finishing (字幕规范化 / 多轨音频混合 / BGM / 调色)
# ---------------------------------------------------------------------------
def handle_stage6_finishing(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """执行 R1 字幕权威路由（如具备证据），并在 ffmpeg 后端执行多轨 48kHz 音频混合。"""
    brief = _load_yaml(ctx.brief_path)
    backend = _resolve_delivery_backend(brief)
    artifacts: List[str] = []
    executed_passes: Dict[str, str] = {}

    subtitles_enabled = bool(_get_nested(brief, "features.subtitles"))
    asr_evidence = ctx.production_dir / "asr-timing-evidence.json"
    script_frozen = bool(_get_nested(brief, "assets.script.frozen"))
    authority_type = str(_get_nested(brief, "content.authority.type") or "")

    sub_route_tool = _locate_tool(ctx, "invoke-frozen-script-subtitle-route.ps1")
    if (
        not ctx.dry_run
        and subtitles_enabled
        and (script_frozen or authority_type == "script")
        and asr_evidence.is_file()
        and sub_route_tool is not None
    ):
        _run_subprocess(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(sub_route_tool),
                "-WorkspaceRoot",
                str(ctx.workspace_root),
            ],
            cwd=ctx.workspace_root,
        )
        canonical_cues = ctx.production_dir / "canonical-subtitle-cues.json"
        if canonical_cues.is_file():
            artifacts.append(str(canonical_cues))
        executed_passes["subtitles"] = "EXECUTED_CANONICAL_ROUTE"
    elif (ctx.production_dir / "canonical-subtitle-cues.json").is_file() and subtitles_enabled:
        executed_passes["subtitles"] = "EXISTING_CANONICAL_CUES"
    else:
        executed_passes["subtitles"] = "DRY_RUN_OR_DEFERRED" if subtitles_enabled else "SKIPPED"

    mixed_audio_path: Optional[Path] = None
    has_real_audio = False
    if backend == "ffmpeg" and not ctx.dry_run:
        asm_report = json.loads((ctx.production_dir / "assembly-report.json").read_text(encoding="utf-8"))
        target_dur = float(asm_report.get("expected_duration_sec") or 0.0)
        work_dir = ctx.production_dir / "_ffmpeg_work"
        work_dir.mkdir(parents=True, exist_ok=True)
        mixed_audio_path, has_real_audio = mix_audio_tracks(
            workspace_root=ctx.workspace_root,
            brief=brief,
            target_duration_sec=target_dur,
            out_wav_path=work_dir / "mixed_audio.wav",
        )
        artifacts.append(str(mixed_audio_path))
        executed_passes["audio_mix"] = "FFMPEG_MIXED_REAL_AUDIO" if has_real_audio else "FFMPEG_SILENCE_FALLBACK"
    else:
        executed_passes["audio_mix"] = "DRY_RUN_OR_DEFERRED"

    executed_passes["background_music"] = (
        "EXECUTED_IN_MIX"
        if backend == "ffmpeg" and not ctx.dry_run and _get_nested(brief, "features.background_music")
        else ("DRY_RUN_OR_DEFERRED" if _get_nested(brief, "features.background_music") else "SKIPPED")
    )
    executed_passes["color"] = "DRY_RUN_OR_DEFERRED" if _get_nested(brief, "features.color") else "SKIPPED"

    report_path = _write_json(
        ctx.production_dir / "finishing-report.json",
        {
            "executed_at": utc_now_iso(),
            "backend": backend,
            "passes": executed_passes,
            "mixed_audio_path": str(mixed_audio_path) if mixed_audio_path else None,
            "has_real_audio": has_real_audio,
            "dry_run": ctx.dry_run,
        },
    )
    artifacts.insert(0, str(report_path))
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"Finishing 阶段完成（subtitles={executed_passes['subtitles']}, audio={executed_passes['audio_mix']}）",
        artifacts=artifacts,
        details={"passes": executed_passes, "has_real_audio": has_real_audio},
    )


# ---------------------------------------------------------------------------
# Stage 7: Pre-Render QA
# ---------------------------------------------------------------------------
def handle_stage7_prerender_qa(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """渲染前确定性检查，确保 Brief / Blueprint / Capability Resolution 齐全。"""
    required_files = (
        ctx.brief_path,
        ctx.production_dir / "edit-blueprint.yaml",
        ctx.production_dir / "capability-resolution.yaml",
    )
    missing = [str(p) for p in required_files if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Pre-Render QA 失败，缺少前置产物: {', '.join(missing)}")

    prep_assert_tool = _locate_tool(ctx, "assert-render-preparation-contract.ps1")
    prep_contract_file = ctx.production_dir / "preparation-contract-result.json"
    contract_asserted = False
    if not ctx.dry_run and prep_assert_tool is not None and prep_contract_file.is_file():
        _run_subprocess(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(prep_assert_tool),
                "-WorkspaceRoot",
                str(ctx.workspace_root),
            ],
            cwd=ctx.workspace_root,
        )
        contract_asserted = True

    report_path = _write_json(
        ctx.production_dir / "prerender-qa-report.json",
        {
            "checked_at": utc_now_iso(),
            "required_artifacts_present": True,
            "render_preparation_contract_asserted": contract_asserted,
            "dry_run": ctx.dry_run,
            "verdict": "PASS",
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"Pre-Render QA 通过（contract_asserted={contract_asserted}）",
        artifacts=[str(report_path)],
        details={"contract_asserted": contract_asserted},
    )


# ---------------------------------------------------------------------------
# Stage 8: Render (纯 FFmpeg 独立合流+字幕烧录 / Resolve 外部交付)
# ---------------------------------------------------------------------------
def handle_stage8_render(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """ffmpeg 后端执行最终封装与可选 ASS 字幕烧录；resolve 后端检查外部成片。"""
    brief = _load_yaml(ctx.brief_path)
    backend = _resolve_delivery_backend(brief)
    out_dir = Path(str(_get_nested(brief, "media.output"))).resolve()
    filename = str(_get_nested(brief, "output.filename"))
    target_path = out_dir / filename

    if backend == "ffmpeg" and not ctx.dry_run:
        asm_report = json.loads((ctx.production_dir / "assembly-report.json").read_text(encoding="utf-8"))
        fin_report = json.loads((ctx.production_dir / "finishing-report.json").read_text(encoding="utf-8"))
        work_dir = ctx.production_dir / "_ffmpeg_work"

        render_res = render_standalone_mp4(
            workspace_root=ctx.workspace_root,
            workflow_root=ctx.workflow_root,
            brief=brief,
            video_timeline_path=Path(asm_report["video_timeline_path"]),
            mixed_audio_path=Path(fin_report["mixed_audio_path"]),
            has_real_audio=bool(fin_report.get("has_real_audio", False)),
            expected_duration_sec=float(asm_report["expected_duration_sec"]),
            work_dir=work_dir,
        )
        manifest_path = _write_json(
            ctx.production_dir / "render-manifest.json",
            {
                "recorded_at": utc_now_iso(),
                "backend": "ffmpeg",
                "target_output_path": str(render_res.final_mp4_path),
                "clean_master_path": str(render_res.clean_master_path),
                "contract_path": str(render_res.contract_path),
                "ass_path": str(render_res.ass_path) if render_res.ass_path else None,
                "has_subtitles": render_res.has_subtitles,
                "has_real_audio": render_res.has_real_audio,
                "ffprobe": render_res.ffprobe_summary,
                "file_exists": render_res.final_mp4_path.is_file(),
                "dry_run": False,
            },
        )
        artifacts = [str(manifest_path), str(render_res.final_mp4_path), str(render_res.contract_path)]
        if render_res.ass_path and render_res.ass_path.is_file():
            artifacts.append(str(render_res.ass_path))
        return StageResult(
            status=STAGE_COMPLETED,
            summary=(
                f"FFmpeg 成片渲染完成（{render_res.width}x{render_res.height}@{render_res.fps}fps, "
                f"{render_res.ffprobe_summary.get('duration_sec')}s, subtitles={render_res.has_subtitles}）"
            ),
            artifacts=artifacts,
            details={
                "backend": "ffmpeg",
                "target_output_path": str(render_res.final_mp4_path),
                "has_subtitles": render_res.has_subtitles,
                "has_real_audio": render_res.has_real_audio,
                "ffprobe": render_res.ffprobe_summary,
            },
        )

    if not ctx.dry_run and not target_path.is_file():
        raise FileNotFoundError(
            f"未检测到渲染产物 {target_path}。Resolve 渲染后端尚未自动触发，请先完成导出或使用 --dry-run。"
        )

    manifest_path = _write_json(
        ctx.production_dir / "render-manifest.json",
        {
            "recorded_at": utc_now_iso(),
            "backend": backend,
            "target_output_path": str(target_path),
            "file_exists": target_path.is_file(),
            "dry_run": ctx.dry_run,
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"Render 阶段完成（target={filename}, dry_run={ctx.dry_run}）",
        artifacts=[str(manifest_path)],
        details={"target_output_path": str(target_path)},
    )


# ---------------------------------------------------------------------------
# Stage 9: Post-Render QA (响度自动校准 + final-artifact-qa.ps1 + FINAL_ARTIFACT_GATE)
# ---------------------------------------------------------------------------
def handle_stage9_post_render_qa(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """在非 dry-run 且具备终片渲染契约时，串联响度校准、黑边/流质检与 FINAL_ARTIFACT_GATE。"""
    contract_path = ctx.production_dir / "final-render-contract.json"
    gate_tool = _locate_tool(ctx, "run-final-artifact-gate.py")
    gate_out = ctx.production_dir / "final-artifact-gate-result.json"

    if not ctx.dry_run and gate_tool is not None and contract_path.is_file():
        contract_doc = json.loads(contract_path.read_text(encoding="utf-8-sig"))
        final_mp4 = Path(str(contract_doc.get("final_artifact_path") or ""))
        has_real_audio = bool(contract_doc.get("has_real_audio", True))
        qa_root = ctx.workspace_root / "video-workflow" / ".qa"
        qa_root.mkdir(parents=True, exist_ok=True)
        artifacts: List[str] = []

        # 1. 若具备真实音轨，调用现有 loudnorm 双遍响度自动校准工具（-PromoteOnPass 原位晋升）
        audio_repair_tool = _locate_tool(ctx, "final-artifact-audio-qa-repair.ps1")
        audio_repair_status = "SKIPPED_NO_REAL_AUDIO"
        if has_real_audio and audio_repair_tool is not None and final_mp4.is_file():
            audio_work = qa_root / "audio-repair"
            _run_subprocess(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(audio_repair_tool),
                    "-VideoPath",
                    str(final_mp4),
                    "-WorkDir",
                    str(audio_work),
                    "-PromoteOnPass",
                ],
                cwd=ctx.workspace_root,
            )
            audio_repair_json = audio_work / "final-artifact-audio-qa-repair.json"
            if audio_repair_json.is_file():
                artifacts.append(str(audio_repair_json))
                rep = json.loads(audio_repair_json.read_text(encoding="utf-8-sig"))
                audio_repair_status = str(rep.get("status") or "PASS")

        # 2. 调用现有 final-artifact-qa.ps1 执行 ffprobe + 抽帧 + 黑边 + 响度检测
        qa_ps1 = _locate_tool(ctx, "final-artifact-qa.ps1")
        qa_report_path: Optional[Path] = None
        if qa_ps1 is not None and final_mp4.is_file():
            run_id = "standalone-qa"
            qa_cmd = [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(qa_ps1),
                "-VideoPath",
                str(final_mp4),
                "-QaRoot",
                str(qa_root),
                "-RunId",
                run_id,
            ]
            if not has_real_audio:
                qa_cmd.append("-SkipAudioLoudness")
            _run_subprocess(qa_cmd, cwd=ctx.workspace_root)
            cand_qa = qa_root / run_id / "final-artifact-qa.json"
            if cand_qa.is_file():
                qa_report_path = cand_qa
                artifacts.append(str(qa_report_path))

        # 3. 调用现有 run-final-artifact-gate.py 执行 R2 终片门禁
        gate_work = qa_root / "gate-work"
        gate_cmd = [
            sys.executable,
            str(gate_tool),
            "--contract",
            str(contract_path),
            "--work-dir",
            str(gate_work),
            "--out",
            str(gate_out),
        ]
        if qa_report_path is not None:
            gate_cmd += ["--qa-report", str(qa_report_path)]
        _run_subprocess(gate_cmd, cwd=ctx.workspace_root)

        if gate_out.is_file():
            artifacts.insert(0, str(gate_out))
            gate_doc = json.loads(gate_out.read_text(encoding="utf-8-sig"))
        else:
            gate_doc = {}

        return StageResult(
            status=STAGE_COMPLETED,
            summary=f"Post-Render FINAL_ARTIFACT_GATE 通过（audio_repair={audio_repair_status}）",
            artifacts=artifacts,
            details={
                "gate_invoked": True,
                "audio_repair_status": audio_repair_status,
                "gate_verdict": gate_doc.get("verdict"),
                "gate_checks": gate_doc.get("checks", {}),
            },
        )

    report_path = _write_json(
        ctx.production_dir / "post-render-qa-report.json",
        {
            "checked_at": utc_now_iso(),
            "gate_invoked": False,
            "reason": "dry_run_mode" if ctx.dry_run else "no_final_render_contract",
            "verdict": "DRY_RUN_PASS" if ctx.dry_run else "DEFERRED",
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary="Post-Render QA 完成（dry-run 跳过真实像素门禁）" if ctx.dry_run else "Post-Render QA 已记录",
        artifacts=[str(report_path)],
        details={"gate_invoked": False},
    )


# ---------------------------------------------------------------------------
# Stage 10: Closeout
# ---------------------------------------------------------------------------
def handle_stage10_closeout(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """汇总全部阶段结果与产物快照，生成最终 closeout-report.json。"""
    brief = _load_yaml(ctx.brief_path)
    stage_statuses = {
        name: state["stages"][name]["status"] for name in PIPELINE_STAGES if name != "stage10_closeout"
    }
    closeout_path = _write_json(
        ctx.production_dir / "closeout-report.json",
        {
            "closed_at": utc_now_iso(),
            "production_id": _get_nested(brief, "production.id"),
            "style_id": _get_nested(brief, "editing.skill"),
            "dry_run": ctx.dry_run,
            "final_state": "DRY_RUN_COMPLETED" if ctx.dry_run else "READY_FOR_OWNER_REVIEW",
            "stage_statuses": stage_statuses,
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary="Closeout 收尾完成",
        artifacts=[str(closeout_path)],
        details={"final_state": "DRY_RUN_COMPLETED" if ctx.dry_run else "READY_FOR_OWNER_REVIEW"},
    )


def build_default_handlers() -> Dict[str, StageHandler]:
    """构建标准 12 阶段默认处理器映射表。"""
    return {
        "stage0_preflight": handle_stage0_preflight,
        "stage1_media_audit": handle_stage1_media_audit,
        "stage2_blueprint": handle_stage2_blueprint,
        "stage2_5_tts_align": handle_stage2_5_tts_align,
        "stage3_capability_resolution": handle_stage3_capability_resolution,
        "stage4_execution_plan": handle_stage4_execution_plan,
        "stage4_5_motion_graphics": handle_stage4_5_motion_graphics,
        "stage5_assembly": handle_stage5_assembly,
        "stage6_finishing": handle_stage6_finishing,
        "stage7_prerender_qa": handle_stage7_prerender_qa,
        "stage8_render": handle_stage8_render,
        "stage9_post_render_qa": handle_stage9_post_render_qa,
        "stage10_closeout": handle_stage10_closeout,
    }
