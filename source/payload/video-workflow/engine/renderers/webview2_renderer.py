"""L3 主渲染器：WebView2Renderer（DIP 依赖 FrameRendererBridge + cut_hash 增量缓存 + 零 Node.js）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional
import hashlib
import json
import os
import shutil
import time

from engine.contracts.renderer_protocol import (
    BaseRenderer,
    FrameBridgeRenderRequest,
    FrameBridgeRenderResult,
    FrameRendererBridge,
    RENDER_STATUS_CACHED,
    RENDER_STATUS_FAILED,
    RENDER_STATUS_RENDERED,
    RenderShotRequest,
    RenderShotResult,
)
from engine.contracts.scene_dsl import validate_scene_dsl
from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR, ManagedSubprocessError
from engine.renderers.ffmpeg.binaries import resolve_media_binary
from engine.storage.atomic_io import atomic_write_json, safe_read_json


def _resolve_stage_runtime_dist(workflow_root: Optional[Path] = None) -> Optional[Path]:
    env_dir = str(os.environ.get("CLIPFORGE_STAGE_RUNTIME_DIR") or "").strip()
    if env_dir and (Path(env_dir) / "index.html").is_file():
        return Path(env_dir).resolve()
    roots = [Path(workflow_root).resolve()] if workflow_root else []
    roots.append(Path(__file__).resolve())
    for base in roots:
        for parent in (base, *base.parents):
            for cand in (parent / "stage-runtime" / "dist", parent / "stage-runtime"):
                if (cand / "index.html").is_file():
                    return cand.resolve()
    return None


def _resolve_host_exe(workflow_root: Optional[Path] = None) -> Optional[Path]:
    env_exe = str(os.environ.get("CLIPFORGE_HOST_EXE") or "").strip()
    if env_exe and Path(env_exe).is_file():
        return Path(env_exe).resolve()
    roots = [Path(workflow_root).resolve()] if workflow_root else []
    roots.append(Path(__file__).resolve())
    for base in roots:
        for parent in (base, *base.parents):
            for cand in (
                parent / "ClipForgeStudio.exe",
                parent / "desktop-shell" / "bin" / "Release" / "net10.0-windows" / "ClipForgeStudio.exe",
            ):
                if cand.is_file():
                    return cand.resolve()
    return None


class SubprocessWebView2Bridge(FrameRendererBridge):
    """默认宿主实现：通过 .NET 10 ClipForgeStudio.exe --render-spec 驱动离屏 WebView2 + FFmpeg bt709。"""

    def __init__(
        self,
        *,
        host_exe: Optional[Path] = None,
        stage_dist_dir: Optional[Path] = None,
        workflow_root: Optional[Path] = None,
    ) -> None:
        self._workflow_root = workflow_root
        self._host_exe = host_exe or _resolve_host_exe(workflow_root)
        self._stage_dist_dir = stage_dist_dir or _resolve_stage_runtime_dist(workflow_root)

    def is_ready(self) -> bool:
        return bool(
            self._host_exe
            and self._host_exe.is_file()
            and self._stage_dist_dir
            and (self._stage_dist_dir / "index.html").is_file()
        )

    def render_spec_to_mp4(self, req: FrameBridgeRenderRequest) -> FrameBridgeRenderResult:
        t0 = time.monotonic()
        if not self.is_ready():
            return FrameBridgeRenderResult(
                ok=False,
                output_mp4_path=req.output_mp4_path,
                error="离屏 WebView2 宿主或纯静态 stage-runtime 未就绪",
            )
        ffmpeg_bin = resolve_media_binary("ffmpeg") or "ffmpeg"
        cmd = [
            str(self._host_exe),
            "--render-spec",
            "--stage-dist",
            str(self._stage_dist_dir),
            "--spec-file",
            str(req.spec_json_path),
            "--asset-base",
            req.asset_base_url,
            "--out",
            str(req.output_mp4_path),
            "--ffmpeg",
            ffmpeg_bin,
            "--frames",
            str(max(1, req.frame_count)),
            "--fps",
            str(max(1, req.fps)),
            "--width",
            str(max(16, req.width)),
            "--height",
            str(max(16, req.height)),
            "--report",
            str(req.report_json_path),
        ]
        try:
            DEFAULT_SUPERVISOR.run(
                cmd,
                run_id=req.run_id,
                timeout=req.timeout_seconds,
                cancel_event=req.cancel_event,
                on_output_line=req.on_output_line,
            )
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            report = safe_read_json(req.report_json_path, default={})
            if req.output_mp4_path.is_file() and req.output_mp4_path.stat().st_size > 0:
                avg_ms = float(report.get("avg_ms_per_frame", 0.0)) if isinstance(report, dict) else 0.0
                return FrameBridgeRenderResult(
                    ok=True,
                    output_mp4_path=req.output_mp4_path,
                    elapsed_ms=elapsed_ms,
                    avg_ms_per_frame=avg_ms,
                )
            err_msg = str(report.get("error") or "离屏渲染未产出有效 MP4") if isinstance(report, dict) else "离屏渲染未产出有效 MP4"
            return FrameBridgeRenderResult(ok=False, output_mp4_path=req.output_mp4_path, elapsed_ms=elapsed_ms, error=err_msg)
        except ManagedSubprocessError as exc:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            return FrameBridgeRenderResult(ok=False, output_mp4_path=req.output_mp4_path, elapsed_ms=elapsed_ms, error=str(exc))


def _compute_shot_cut_hash(request: RenderShotRequest) -> str:
    payload = {
        "renderer": "webview2_stage_runtime_v1",
        "shot_id": request.shot_id,
        "dsl": request.dsl.to_dict(),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


class WebView2Renderer(BaseRenderer):
    """ClipForge 默认生产主渲染器：基于内嵌纯静态 stage-runtime 与 .NET 10 离屏 WebView2。"""

    renderer_id: str = "webview2_stage_runtime"

    def __init__(
        self,
        bridge: Optional[FrameRendererBridge] = None,
        *,
        workflow_root: Optional[Path] = None,
    ) -> None:
        self.bridge: FrameRendererBridge = bridge or SubprocessWebView2Bridge(workflow_root=workflow_root)

    def is_available(self) -> bool:
        return self.bridge.is_ready()

    def render_shot(self, request: RenderShotRequest) -> RenderShotResult:
        t0 = time.monotonic()
        dsl_dict = request.dsl.to_dict()
        errs = validate_scene_dsl(dsl_dict)
        timing = dsl_dict.get("timing") if isinstance(dsl_dict.get("timing"), dict) else {}
        typo = dsl_dict.get("typography") if isinstance(dsl_dict.get("typography"), dict) else {}
        dur_sec = float(timing.get("duration_sec") or 3.0)
        fps = max(1, int(timing.get("fps") or 30))
        width = max(16, int(timing.get("width") or 1920))
        height = max(16, int(timing.get("height") or 1080))
        if errs:
            return RenderShotResult(
                shot_id=request.shot_id,
                clip_path=request.out_clip_path,
                status=RENDER_STATUS_FAILED,
                render_mode="failed",
                duration_sec=dur_sec,
                degrade_reason="; ".join(errs),
            )

        cut_hash = _compute_shot_cut_hash(request)
        if request.dry_run:
            return RenderShotResult(
                shot_id=request.shot_id,
                clip_path=request.out_clip_path,
                status=RENDER_STATUS_RENDERED,
                render_mode="dry_run",
                duration_sec=dur_sec,
                cache_key=cut_hash,
            )

        # 按 cut_hash 命中单段增量缓存（保障 15s 单镜局部重渲）
        cuts_cache_dir = request.work_dir / "rendered-cuts"
        cuts_cache_dir.mkdir(parents=True, exist_ok=True)
        cached_clip = cuts_cache_dir / f"{cut_hash}.mp4"
        if cached_clip.is_file() and cached_clip.stat().st_size > 1024:
            request.out_clip_path.parent.mkdir(parents=True, exist_ok=True)
            if cached_clip.resolve() != request.out_clip_path.resolve():
                shutil.copy2(cached_clip, request.out_clip_path)
            return RenderShotResult(
                shot_id=request.shot_id,
                clip_path=request.out_clip_path,
                status=RENDER_STATUS_CACHED,
                render_mode="cached",
                duration_sec=dur_sec,
                cache_key=cut_hash,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
            )

        frame_count = max(1, int(round(dur_sec * fps)))
        spec_file = request.work_dir / f"{request.shot_id}_{cut_hash}_spec.json"
        report_file = request.work_dir / f"{request.shot_id}_{cut_hash}_report.json"

        load_payload: Dict[str, Any] = {
            "sceneKind": "legacy_shot",
            "width": width,
            "height": height,
            "fps": fps,
            "durationInFrames": frame_count,
            "shotSpec": {
                "shot_id": request.shot_id,
                "duration_sec": dur_sec,
                "width": width,
                "height": height,
                "fps": fps,
                "headline": str(typo.get("headline") or ""),
                "subtitle": str(typo.get("subheadline") or typo.get("subtitle") or ""),
                "fx_style": request.dsl.fx_style,
                "motion_spec": {
                    "stage_container": request.dsl.stage_container,
                    "camera_motion": request.dsl.camera_motion,
                },
            },
        }
        atomic_write_json(spec_file, load_payload)

        request.out_clip_path.parent.mkdir(parents=True, exist_ok=True)
        bridge_req = FrameBridgeRenderRequest(
            spec_json_path=spec_file,
            output_mp4_path=request.out_clip_path,
            report_json_path=report_file,
            width=width,
            height=height,
            fps=fps,
            frame_count=frame_count,
            asset_base_url=request.media_server_base_url,
            run_id=request.run_id,
            timeout_seconds=max(30, request.timeout_seconds),
            cancel_event=request.cancel_event,
            on_output_line=request.on_output_line,
        )
        bridge_res = self.bridge.render_spec_to_mp4(bridge_req)
        if bridge_res.ok:
            if request.out_clip_path.is_file():
                shutil.copy2(request.out_clip_path, cached_clip)
            return RenderShotResult(
                shot_id=request.shot_id,
                clip_path=request.out_clip_path,
                status=RENDER_STATUS_RENDERED,
                render_mode="webview2_stage_runtime",
                duration_sec=dur_sec,
                cache_key=cut_hash,
                elapsed_ms=bridge_res.elapsed_ms,
            )

        return RenderShotResult(
            shot_id=request.shot_id,
            clip_path=request.out_clip_path,
            status=RENDER_STATUS_FAILED,
            render_mode="failed",
            duration_sec=dur_sec,
            cache_key=cut_hash,
            degrade_reason=bridge_res.error,
            elapsed_ms=bridge_res.elapsed_ms,
        )
