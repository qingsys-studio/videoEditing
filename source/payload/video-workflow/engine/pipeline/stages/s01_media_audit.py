"""Stage 1: Media Audit 素材审计、横竖屏自适应与多模态识意门禁。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import json
import struct
import subprocess

import yaml

from engine.contracts.visual_analysis import VISUAL_ANALYSIS_PROMPT, parse_visual_analysis_json
from engine.llm_adapter import OpenAICompatibleAdapter, load_llm_config
from engine.pipeline.stages.common import (
    AUDIO_EXTS,
    IMAGE_EXTS,
    SCRIPT_EXTS,
    SUBTITLE_EXTS,
    VIDEO_EXTS,
    _get_nested,
    _load_yaml,
    _work_dir,
    _write_json,
)
from engine.renderers.ffmpeg.binaries import resolve_media_binary
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.storage.atomic_io import atomic_write_yaml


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
                return adapter.describe_image(frame_png, prompt=VISUAL_ANALYSIS_PROMPT)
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

    # 只要非 dry-run 且配置了 API Key，直接启用原生多模态看图识意（含 deepseek-flash V4.1-Flash 等原生多模态模型）
    ignore_cache = bool(ctx.options.get("ignore_cache", False))
    vision_adapter: Optional[OpenAICompatibleAdapter] = None
    vision_skipped_reason = ""
    if not ctx.dry_run:
        llm_cfg = load_llm_config(workspace_root=ctx.workspace_root, workflow_root=ctx.workflow_root)
        if ctx.options.get("vision_mock_provider"):
            vision_adapter = OpenAICompatibleAdapter(config=llm_cfg, mock_response_provider=ctx.options.get("vision_mock_provider"))
        elif llm_cfg.api_key or llm_cfg.vision_api_key:
            vision_adapter = OpenAICompatibleAdapter(config=llm_cfg)
        else:
            vision_skipped_reason = "未配置模型 API Key，跳过多模态视觉识意"

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "video": [],
        "image": [],
        "audio": [],
        "subtitle": [],
        "script": [],
        "other": [],
    }
    manifest_reused = 0
    vision_annotated = 0
    vision_failed = 0
    vision_errors: List[str] = []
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

            desc = "" if ignore_cache else (manifest_map.get(rel) or manifest_map.get(entry.name) or "")
            desc_source = "media-manifest.yaml" if desc else ""
            if desc:
                manifest_reused += 1
            if not desc and not ignore_cache:
                sidecar_txt = entry.with_suffix(".txt")
                if sidecar_txt.is_file():
                    desc = sidecar_txt.read_text(encoding="utf-8", errors="replace").strip()
                    desc_source = f"sidecar:{sidecar_txt.name}"
                    manifest_reused += 1
            if not desc and vision_adapter is not None:
                try:
                    if cat == "image":
                        vdesc = vision_adapter.describe_image(entry, prompt=VISUAL_ANALYSIS_PROMPT)
                    else:
                        vdesc = _try_vision_describe_asset(vision_adapter, entry, cat, tmp_frame_dir)
                    if vdesc:
                        va = parse_visual_analysis_json(vdesc)
                        desc = va.semantic_summary
                        item["visual_analysis"] = va.to_dict()
                        desc_source = "vision_llm"
                        vision_annotated += 1
                except Exception as exc:  # noqa: BLE001
                    vision_failed += 1
                    vision_errors.append(f"{entry.name}: {str(exc)[:140]}")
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
    if str(fmt_cfg.get("aspect_mode") or "").strip().lower() == "auto" and ctx.run_dir is None:
        # 仅无 Run 隔离的旧工作区保留兼容写 brief.yaml；Run 模式下绝不回头覆写 brief.snapshot.yaml
        fmt_cfg["orientation"] = aspect_rec["orientation"]
        fmt_cfg["width"] = aspect_rec["width"]
        fmt_cfg["height"] = aspect_rec["height"]
        fmt_cfg["aspect_decision_reason"] = aspect_rec["reason"]
        atomic_write_yaml(ctx.brief_path, brief)

    # 自动读取 media/ 目录内的 .md 项目信息/剧本说明文档（解决用户把 .md 放入素材夹却未被读取的问题）
    discovered_md_texts: List[str] = []
    for sc_item in buckets["script"]:
        sc_path = Path(str(sc_item.get("absolute_path") or ""))
        if sc_path.is_file() and sc_path.suffix.lower() in (".md", ".txt"):
            txt = sc_path.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                discovered_md_texts.append(f"【{sc_path.name}】\n{txt[:3000]}")
    merged_md_context = "\n\n".join(discovered_md_texts)
    if merged_md_context:
        content_blk = brief.setdefault("content", {})
        proj_blk = content_blk.get("project_context")
        if not isinstance(proj_blk, dict) or not str(proj_blk.get("summary_text") or "").strip():
            content_blk["project_context"] = {
                "source": "media_dir_auto_discovered",
                "summary_text": merged_md_context,
            }
            if ctx.run_dir is None:
                atomic_write_yaml(ctx.brief_path, brief)

    # Fail-Closed 门禁：仅当视觉模型不是因接口不支持 image_url (400/unsupported) 而失败时才阻断
    non_unsupported_err = [e for e in vision_errors if not any(k in e.lower() for k in ("400", "image_url", "multimodal", "vision", "not support"))]
    if (
        not ctx.dry_run
        and vision_adapter is not None
        and vision_annotated == 0
        and vision_failed > 0
        and len(non_unsupported_err) > 0
        and not bool(ctx.options.get("allow_vision_failure", False))
    ):
        raise RuntimeError(
            f"Stage 1 视觉识意门禁阻断：已配置视觉模型但 {vision_failed} 个素材识意全部失败，"
            f"请检查视觉模型配置/网络（首个错误: {non_unsupported_err[0]}）"
        )

    audit_payload: Dict[str, Any] = {
        "audited_at": utc_now_iso(),
        "media_input": str(media_input),
        "counts": counts,
        "manifest_reused_count": manifest_reused,
        "vision_annotated_count": vision_annotated,
        "vision_failed_count": vision_failed,
        "vision_skipped_reason": vision_skipped_reason,
        "discovered_context_markdown": merged_md_context,
        "vision_errors": vision_errors[:10],
        "aspect_recommendation": aspect_rec,
        "assets": buckets,
    }
    if not ctx.dry_run:
        from engine.pipeline.media_content_qa import synthesize_media_content_qa
        audit_payload["content_qa"] = synthesize_media_content_qa(
            workspace_root=ctx.workspace_root,
            workflow_root=ctx.workflow_root,
            media_audit=audit_payload,
            brief=brief,
        )
    audit_path = _write_json(_work_dir(ctx) / "media-audit.json", audit_payload)
    err_hint = f", err={vision_errors[0][:80]}" if vision_errors else ""
    return StageResult(
        status=STAGE_COMPLETED,
        summary=(
            f"素材审计完成: video={counts['video']}, image={counts['image']}, "
            f"aspect={aspect_rec['recommended_aspect']}, "
            f"manifest_reused={manifest_reused}, vision_described={vision_annotated}, vision_failed={vision_failed}{err_hint}"
        ),
        artifacts=[str(audit_path)],
        details={
            "counts": counts,
            "manifest_reused_count": manifest_reused,
            "vision_annotated_count": vision_annotated,
            "vision_failed_count": vision_failed,
            "vision_errors": vision_errors[:10],
            "aspect_recommendation": aspect_rec,
        },
    )
