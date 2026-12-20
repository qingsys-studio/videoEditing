"""默认生产渲染器：基于 Scene JSON DSL + 预编译 MotionStudio Bundle + 本地 HTTP 取图 + 2 路可控并发。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
import hashlib
import json
import os
import re
import shlex
import subprocess
import threading
import time

from engine.contracts.renderer_protocol import (
    BaseRenderer,
    RENDER_STATUS_CACHED,
    RENDER_STATUS_DEGRADED_FALLBACK,
    RENDER_STATUS_RENDERED,
    RenderShotRequest,
    RenderShotResult,
)
from engine.contracts.run_models import utc_now_iso
from engine.contracts.scene_dsl import build_scene_dsl_from_shot, validate_scene_dsl
from engine.fx_library import get_fx_style, recommend_fx_style
from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR, ManagedSubprocessError, strip_ansi
from engine.renderers.experimental_tsx_renderer import is_experimental_tsx_enabled, try_generate_experimental_tsx
from engine.renderers.motion_cache import compute_motion_cache_key
from engine.renderers.registry import MotionStudioConfig, load_motion_studio_config
from engine.renderers.subtitle_slicer import build_shot_subtitle_overlay, load_run_subtitle_cues
from engine.renderers.ffmpeg.binaries import (
    _escape_drawtext,
    _find_system_fontfile,
    resolve_media_binary,
    summarize_ffprobe,
)
from engine.storage.atomic_io import atomic_write_json, safe_read_json, safe_read_yaml, sha256_file
from engine.storage.run_store import resolve_effective_work_dir


class MotionGraphicsRunnerError(RuntimeError):
    """Stage 4.5 渲染调度失败异常。"""


@dataclass
class MotionShotRenderRecord:
    shot_id: str
    beat_id: str
    clip_path: Path
    cache_key: str
    cache_hit: bool
    mode: str  # dsl_3d | cached | experimental_tsx | degraded_placeholder | dry_run
    duration_sec: float
    timeline_start_sec: float
    sfx_count: int
    degrade_reason: str = ""
    custom_scene_file: Optional[str] = None


@dataclass
class MotionGraphicsPassResult:
    manifest_path: Path
    sfx_cues_path: Optional[Path]
    records: List[MotionShotRenderRecord]
    cache_hits: int
    rendered_count: int
    degraded_count: int
    external_cli_used: bool
    total_sfx_cues: int


def _split_cli_command(cli_command: str) -> List[str]:
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in ('"', "'") else p for p in shlex.split(cli_command, posix=False)]


def _detect_studio_root(cli_command: str) -> Optional[Path]:
    for part in _split_cli_command(cli_command):
        p = Path(part)
        if p.suffix.lower() in (".mjs", ".js", ".ts") and p.is_file():
            return p.parent.resolve()
    return None


def _run_subprocess(
    cmd: Sequence[str],
    timeout: int,
    cancel_event: Optional[threading.Event] = None,
    register_process: Optional[Callable[[Optional[subprocess.Popen[str]]], None]] = None,
    on_output_line: Optional[Callable[[str], None]] = None,
    run_id: str = "default",
) -> subprocess.CompletedProcess[str]:
    try:
        return DEFAULT_SUPERVISOR.run_managed_subprocess(
            cmd, run_id=run_id, timeout=timeout, cancel_event=cancel_event, on_output_line=on_output_line
        )
    except ManagedSubprocessError as exc:
        raise MotionGraphicsRunnerError(str(exc)) from exc


def _render_high_contrast_fallback_clip(
    out_path: Path, width: int, height: int, fps: float, duration_sec: float, shot_id: str, motion_spec: Dict[str, Any]
) -> None:
    ffmpeg_bin = resolve_media_binary("ffmpeg")
    if ffmpeg_bin is None:
        raise MotionGraphicsRunnerError("未找到 ffmpeg，无法生成 Stage 4.5 降级占位视频")
    props = motion_spec.get("props") if isinstance(motion_spec.get("props"), dict) else {}
    headline = str(props.get("headline") or props.get("title") or shot_id)
    base_src = f"color=c=#0F172A:s={width}x{height}:r={fps}:d={duration_sec:.3f}"
    font_opt = _find_system_fontfile()
    font_arg = f":fontfile='{font_opt}'" if font_opt else ""
    vf = (
        f"drawbox=x=36:y=36:w={width - 72}:h={height - 72}:color=#38BDF8@0.55:t=4,"
        f"drawtext=text='{_escape_drawtext(headline)}'{font_arg}:fontcolor=white:fontsize={max(32, int(min(width, height) * 0.056))}"
        f":x=(w-text_w)/2:y=(h-text_h)/2,format=yuv420p,setsar=1"
    )
    cmd = [ffmpeg_bin, "-y", "-hide_banner", "-f", "lavfi", "-i", base_src, "-vf", vf, "-t", f"{duration_sec:.3f}", "-r", f"{fps}", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", str(out_path)]
    try:
        _run_subprocess(cmd, timeout=90)
    except MotionGraphicsRunnerError:
        _run_subprocess([ffmpeg_bin, "-y", "-hide_banner", "-f", "lavfi", "-i", base_src, "-vf", "format=yuv420p,setsar=1", "-t", f"{duration_sec:.3f}", "-r", f"{fps}", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", str(out_path)], timeout=90)


def _compute_shot_timeline_starts(shots: Sequence[Dict[str, Any]]) -> List[float]:
    starts: List[float] = []
    cur_t = 0.0
    for shot in shots:
        dur = float(shot.get("timeline_duration_sec") or shot.get("duration_sec") or 2.0)
        starts.append(round(cur_t, 3))
        cur_t += dur
    return starts


class MotionStudioDSLRenderer(BaseRenderer):
    """默认生产 DSL 渲染器：严格校验 SceneDSL -> 调预编译 MotionStudio Bundle -> 显式报告降级。"""

    renderer_id = "motion_studio_dsl_v2"

    def __init__(self, config: MotionStudioConfig) -> None:
        self.config = config

    def is_available(self) -> bool:
        return bool(self.config.cli_command)

    def render_shot(self, request: RenderShotRequest) -> RenderShotResult:
        t0 = time.monotonic()
        dsl_dict = request.dsl.to_dict()
        dsl_errors = validate_scene_dsl(dsl_dict)
        if dsl_errors:
            raise MotionGraphicsRunnerError("SceneDSL 强校验失败: " + "; ".join(dsl_errors))

        timing = dsl_dict["timing"]
        w, h, fps, dur = int(timing["width"]), int(timing["height"]), float(timing["fps"]), float(timing["duration_sec"])
        motion_spec = {
            "stage_container": dsl_dict["stage_container"],
            "fx_style": dsl_dict["fx_style"],
            "lookdev_preset": dsl_dict["color_theme"],
            "camera_rig": dsl_dict["camera_motion"],
            "visual_metaphor": dsl_dict["typography"].get("subtext", ""),
            "sfx_cues": dsl_dict["sfx_cues"],
            "props": dict(dsl_dict["raw_props"]),
        }
        if request.dry_run:
            return RenderShotResult(request.shot_id, request.out_clip_path, RENDER_STATUS_RENDERED, "dry_run", dur)

        spec_path = request.out_clip_path.with_suffix(".spec.json")
        sfx_out_path = request.out_clip_path.with_suffix(".sfx.json")
        atomic_write_json(
            spec_path,
            {
                "shot_id": request.shot_id,
                "beat_id": request.beat_id,
                "width": w,
                "height": h,
                "fps": fps,
                "duration_sec": dur,
                "media_input": str(request.media_input) if request.media_input else "",
                "reserve_subtitle_zone": dsl_dict["reserve_subtitle_zone"],
                "fx_style": dsl_dict["fx_style"],
                "fx_preset": dsl_dict["fx_preset"],
                "scene_dsl": dsl_dict,
                "motion_spec": motion_spec,
                "subtitle_overlay": dsl_dict.get("raw_props", {}).get("_subtitle_overlay"),
            },
        )

        sfx_events: List[Dict[str, Any]] = []
        custom_scene_str: Optional[str] = None
        if self.is_available():
            cli_parts = _split_cli_command(self.config.cli_command)
            base_cmd = [*cli_parts, "--spec", str(spec_path), "--out", str(request.out_clip_path), "--sfx-out", str(sfx_out_path)]
            custom_file = try_generate_experimental_tsx(
                workspace_root=request.workspace_root,
                workflow_root=request.workflow_root,
                shot_id=request.shot_id,
                motion_spec=motion_spec,
                studio_root=_detect_studio_root(self.config.cli_command),
            )
            attempts = ([([*base_cmd, "--scene-file", str(custom_file)], True)] if custom_file else []) + [(base_cmd, False)]
            for cmd_to_run, is_custom in attempts:
                try:
                    _run_subprocess(
                        cmd_to_run,
                        timeout=request.timeout_seconds,
                        cancel_event=request.cancel_event,
                        on_output_line=request.on_output_line,
                        run_id=request.run_id,
                    )
                    if request.out_clip_path.is_file():
                        probe = summarize_ffprobe(request.out_clip_path)
                        if probe.get("video_codec") and probe.get("width", 0) > 0 and probe.get("duration_sec", 0) > 0:
                            if sfx_out_path.is_file():
                                ext = safe_read_json(sfx_out_path, default={})
                                cues = ext.get("cues") if isinstance(ext, dict) else ext
                                if isinstance(cues, list):
                                    sfx_events = [c for c in cues if isinstance(c, dict)]
                            return RenderShotResult(
                                shot_id=request.shot_id,
                                clip_path=request.out_clip_path,
                                status=RENDER_STATUS_RENDERED,
                                render_mode="vibe_motion_tsx" if is_custom else "dsl_3d",
                                duration_sec=dur,
                                sfx_cues=sfx_events,
                                custom_scene_file=str(custom_file) if is_custom else None,
                                elapsed_ms=int((time.monotonic() - t0) * 1000),
                            )
                    degrade_reason = "外部渲染器未产出有效视频流"
                except MotionGraphicsRunnerError as exc:
                    if "PIPELINE_CANCELLED" in str(exc):
                        raise
                    degrade_reason = strip_ansi(str(exc))[:300]
                    if is_custom and request.on_output_line:
                        request.on_output_line(f"[Vibe-Motion] {request.shot_id} 原创代码渲染异常，自动无感回退至极速预制轨...")
        else:
            degrade_reason = "未配置外部 MotionStudio 渲染器"

        _render_high_contrast_fallback_clip(request.out_clip_path, w, h, fps, dur, request.shot_id, motion_spec)
        return RenderShotResult(
            shot_id=request.shot_id,
            clip_path=request.out_clip_path,
            status=RENDER_STATUS_DEGRADED_FALLBACK,
            render_mode="degraded_placeholder",
            duration_sec=dur,
            degrade_reason=degrade_reason,
            sfx_cues=dsl_dict["sfx_cues"],
            elapsed_ms=int((time.monotonic() - t0) * 1000),
        )


def run_motion_graphics_pass(
    workspace_root: Path,
    workflow_root: Path,
    brief: Dict[str, Any],
    blueprint: Dict[str, Any],
    dry_run: bool = False,
    studio_config: Optional[MotionStudioConfig] = None,
    progress_callback: Optional[Callable[[str, int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    register_process: Optional[Callable[[Optional[subprocess.Popen[str]]], None]] = None,
    max_workers: int = 2,
) -> MotionGraphicsPassResult:
    """执行 Stage 4.5 DSL 渲染调度（2 路可控并发 + SHA256 缓存 + 显式降级记录）。"""
    work_dir = resolve_effective_work_dir(workspace_root)
    rendered_dir = work_dir / "rendered-graphics"
    rendered_dir.mkdir(parents=True, exist_ok=True)
    cache_index_path = rendered_dir / ".cache-index.json"
    cache_index = safe_read_json(cache_index_path, default={})
    if not isinstance(cache_index, dict):
        cache_index = {}

    cfg = studio_config if studio_config is not None else load_motion_studio_config(workspace_root, workflow_root)
    env_to = str(os.environ.get("VEW_SHOT_RENDER_TIMEOUT_SEC") or "").strip()
    hard_timeout = max(2, int(env_to)) if env_to.isdigit() else max(90, int(cfg.timeout_seconds))
    renderer = MotionStudioDSLRenderer(MotionStudioConfig(cfg.cli_command, hard_timeout, cfg.source))
    use_external = renderer.is_available() and not dry_run
    exp_flag = is_experimental_tsx_enabled(workflow_root)
    renderer_id = f"dsl:{cfg.cli_command}:exp={exp_flag}" if use_external else ("dry_run" if dry_run else "fallback_v2")

    fmt = brief.get("format") or {}
    w, h, fps = int(fmt.get("width") or 1080), int(fmt.get("height") or 1920), float(fmt.get("fps") or 30)
    media_in_str = str((brief.get("media") or {}).get("input") or "").strip()
    media_in = Path(media_in_str).resolve() if media_in_str else None
    all_shots = ((blueprint.get("assembly_plan") or {}).get("shots") or [])
    starts = _compute_shot_timeline_starts(all_shots)
    mg_items = [(i, sh) for i, sh in enumerate(all_shots) if isinstance(sh, dict) and sh.get("shot_kind") == "motion_graphic"]
    total = max(1, len(mg_items))

    features_sub = bool((brief.get("features") or {}).get("subtitles", True))
    delivery_burn = (brief.get("delivery") or {}).get("burn_subtitles")
    reserve_sub = features_sub and (True if delivery_burn is None else bool(delivery_burn))
    proj_ctx = str((((brief.get("content") or {}).get("project_context")) or {}).get("summary_text") or "")

    records_by_idx: Dict[int, MotionShotRenderRecord] = {}
    collected_sfx: List[Dict[str, Any]] = []
    cache_hits, rendered_count, degraded_count = 0, 0, 0
    pending_tasks: List[tuple[int, int, RenderShotRequest, str, float]] = []

    all_sub_cues = load_run_subtitle_cues(work_dir)
    delivery_cfg = brief.get("delivery") or {}
    req_sub_style = str(delivery_cfg.get("subtitle_style") or "auto").strip()
    req_sub_fs = delivery_cfg.get("subtitle_font_size")
    req_sub_effect = str(delivery_cfg.get("subtitle_effect") or "auto").strip()
    beat_sub_map = {
        str(b.get("beat_id") or ""): str(b.get("subtitle_style") or "").strip()
        for b in (blueprint.get("beats") or [])
        if isinstance(b, dict) and str(b.get("subtitle_style") or "").strip()
    }
    _MULTI_SUB_CYCLE = ("gold_luxury_serif", "neon_cyber_glow", "typewriter_terminal", "kinetic_karaoke", "glass_pill")
    all_mg_only = len(mg_items) == len(all_shots) and len(mg_items) > 0
    motion_sub_active = use_external and reserve_sub and bool(all_sub_cues) and all_mg_only

    from engine.renderers.ffmpeg.beat_detector import detect_wav_beats
    audio_cfg = brief.get("audio") or {}
    bgm_wav = Path(str(audio_cfg.get("bgm_path") or "")) if audio_cfg.get("bgm_path") else (workflow_root / "runtime" / "music" / f"{str(audio_cfg.get('bgm_track_id') or '').strip()}.wav")
    total_video_dur = sum(float(s.get("timeline_duration_sec") or s.get("duration_sec") or 2.0) for s in all_shots if isinstance(s, dict))
    beat_info = detect_wav_beats(bgm_wav if bgm_wav.is_file() else None, total_duration_sec=total_video_dur)

    for order_i, (idx, shot) in enumerate(mg_items):
        shot_id = str(shot.get("shot_id") or f"MG-{idx + 1:02d}")
        beat_id = str(shot.get("beat_id") or "")
        dur = float(shot.get("timeline_duration_sec") or shot.get("duration_sec") or 2.0)
        ms = dict(shot.get("motion_spec") or shot.get("motion_graphic_spec") or {})
        props_copy = dict(ms.get("props") or {}) if isinstance(ms.get("props"), dict) else {}
        props_copy.setdefault("beat_times_sec", beat_info["beat_times_sec"])
        props_copy.setdefault("bgm_bpm", beat_info["bgm_bpm"])
        props_copy.setdefault("shot_start_sec", starts[idx])
        if motion_sub_active:
            shot_sub_style = (
                str(shot.get("subtitle_style") or props_copy.get("subtitle_style") or "").strip()
                or beat_sub_map.get(beat_id, "")
                or (_MULTI_SUB_CYCLE[order_i % len(_MULTI_SUB_CYCLE)] if req_sub_style == "multi_showcase" else req_sub_style)
            )
            shot_sub_eff = "auto" if (shot_sub_style != req_sub_style) else req_sub_effect
            props_copy["_subtitle_overlay"] = build_shot_subtitle_overlay(
                all_sub_cues,
                starts[idx],
                dur,
                str(ms.get("stage_container") or ""),
                requested_style=shot_sub_style,
                enabled=True,
                hide_bottom_subtitle=bool(shot.get("hide_bottom_subtitle", False)),
                font_size=int(req_sub_fs) if req_sub_fs else None,
                requested_effect=shot_sub_eff,
                workflow_root=workflow_root,
            )
        ms["props"] = props_copy
        fx_id = str(ms.get("fx_style") or (brief.get("editing") or {}).get("fx_style_recommended") or "tech-cyber-telemetry").strip()
        fx_entry = get_fx_style(workflow_root, fx_id) or recommend_fx_style(workflow_root, context_text=proj_ctx, requested_fx_style=fx_id)
        dsl = build_scene_dsl_from_shot(
            shot_id=shot_id,
            beat_id=beat_id,
            motion_spec=ms,
            fx_style=fx_entry.style_id if fx_entry else fx_id,
            fx_preset=fx_entry.load_preset() if fx_entry else {},
            width=w,
            height=h,
            fps=fps,
            duration_sec=dur,
            reserve_subtitle_zone=reserve_sub,
        )
        ckey = compute_motion_cache_key(dsl.to_dict(), w, h, fps, dur, media_in, renderer_id)
        out_clip = rendered_dir / f"{shot_id}.mp4"
        cached = cache_index.get(shot_id) if isinstance(cache_index.get(shot_id), dict) else None
        if not dry_run and cached and cached.get("cache_key") == ckey and out_clip.is_file() and out_clip.stat().st_size > 1024:
            cache_hits += 1
            sfx_c = list(cached.get("sfx_cues") or [])
            records_by_idx[order_i] = MotionShotRenderRecord(shot_id, beat_id, out_clip, ckey, True, "cached", dur, starts[idx], len(sfx_c))
            for c in sfx_c:
                collected_sfx.append({**c, "shot_id": shot_id, "time_sec": round(starts[idx] + float(c.get("offset_sec") or 0), 3)})
            if progress_callback:
                progress_callback(f"[{order_i + 1}/{total}] {shot_id} 命中缓存，跳过重渲", order_i + 1, total)
        else:
            rendered_count += 1
            req = RenderShotRequest(
                shot_id=shot_id,
                beat_id=beat_id,
                dsl=dsl,
                out_clip_path=out_clip,
                work_dir=work_dir,
                workspace_root=workspace_root,
                workflow_root=workflow_root,
                media_input=media_in,
                timeout_seconds=hard_timeout,
                dry_run=dry_run,
                cancel_event=cancel_event,
                on_output_line=(lambda ln, sid=shot_id, oi=order_i: progress_callback(f"[{oi + 1}/{total}] {sid} {ln}", oi, total)) if progress_callback else None,
            )
            pending_tasks.append((order_i, idx, req, ckey, starts[idx]))

    # 并发渲染前先串行预编译热身（180s 独立超时），防止首次 S01/S02 并发冷编译互抢超限
    if use_external and pending_tasks:
        if progress_callback:
            progress_callback("正在预编译 MotionStudio Bundle（仅首次较慢）...", 0, total)
        try:
            _run_subprocess(
                [*_split_cli_command(cfg.cli_command), "--prepare-only"],
                timeout=180,
                cancel_event=cancel_event,
                on_output_line=(lambda ln: progress_callback(f"[预编译] {ln}", 0, total)) if progress_callback else None,
            )
        except MotionGraphicsRunnerError as exc:
            if "PIPELINE_CANCELLED" in str(exc):
                raise
            if progress_callback:
                progress_callback(f"[预编译警告] {strip_ansi(str(exc))[:140]}，继续尝试单镜渲染", 0, total)

    def _exec_one(item: tuple[int, int, RenderShotRequest, str, float]) -> tuple[int, RenderShotResult, str, float]:
        oi, _idx, req, ckey, st = item
        if progress_callback:
            progress_callback(f"[{oi + 1}/{total}] {req.shot_id} 启动预编译 DSL 渲染...", oi, total)
        res = renderer.render_shot(req)
        if res.status == RENDER_STATUS_DEGRADED_FALLBACK and progress_callback:
            progress_callback(f"[{oi + 1}/{total}] WARN 镜头 {req.shot_id} 发生降级 ({res.degrade_reason[:100]})", oi + 1, total)
        return oi, res, ckey, st

    workers = 1 if (dry_run or len(pending_tasks) <= 1) else max(1, min(2, max_workers))
    if workers == 1:
        results = [_exec_one(t) for t in pending_tasks]
    else:
        results = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_exec_one, t) for t in pending_tasks]
            for f in as_completed(futs):
                results.append(f.result())

    for oi, res, ckey, st in results:
        if res.status == RENDER_STATUS_DEGRADED_FALLBACK:
            degraded_count += 1
        rec = MotionShotRenderRecord(
            shot_id=res.shot_id,
            beat_id=pending_tasks[0][2].beat_id if False else next(t[2].beat_id for t in pending_tasks if t[0] == oi),
            clip_path=res.clip_path,
            cache_key=ckey,
            cache_hit=False,
            mode=res.render_mode,
            duration_sec=res.duration_sec,
            timeline_start_sec=st,
            sfx_count=len(res.sfx_cues),
            degrade_reason=res.degrade_reason,
            custom_scene_file=res.custom_scene_file,
        )
        records_by_idx[oi] = rec
        if not dry_run and res.status == RENDER_STATUS_RENDERED:
            cache_index[res.shot_id] = {"cache_key": ckey, "mode": res.render_mode, "sfx_cues": res.sfx_cues}
        for c in res.sfx_cues:
            collected_sfx.append({**c, "shot_id": res.shot_id, "time_sec": round(st + float(c.get("offset_sec") or 0), 3)})

    atomic_write_json(cache_index_path, cache_index)
    ordered_records = [records_by_idx[i] for i in sorted(records_by_idx.keys())]
    sfx_path = work_dir / "sfx-cues.json"
    if collected_sfx:
        atomic_write_json(sfx_path, {"updated_at": utc_now_iso(), "cues": sorted(collected_sfx, key=lambda x: x["time_sec"])})

    manifest_path = work_dir / "motion-graphics-manifest.json"
    atomic_write_json(
        manifest_path,
        {
            "generated_at": utc_now_iso(),
            "renderer_id": renderer_id,
            "external_cli_used": use_external,
            "experimental_custom_tsx": exp_flag,
            "motion_subtitles_rendered": motion_sub_active,
            "cache_hits": cache_hits,
            "rendered_count": rendered_count,
            "degraded_count": degraded_count,
            "records": [
                {
                    "shot_id": r.shot_id,
                    "beat_id": r.beat_id,
                    "clip_path": str(r.clip_path),
                    "render_mode": r.mode,
                    "cache_hit": r.cache_hit,
                    "degrade_reason": r.degrade_reason,
                    "duration_sec": r.duration_sec,
                }
                for r in ordered_records
            ],
        },
    )
    return MotionGraphicsPassResult(
        manifest_path=manifest_path,
        sfx_cues_path=sfx_path if collected_sfx else None,
        records=ordered_records,
        cache_hits=cache_hits,
        rendered_count=rendered_count,
        degraded_count=degraded_count,
        external_cli_used=use_external,
        total_sfx_cues=len(collected_sfx),
    )
