"""Stage 6: Finishing 多轨混音与精修。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import json

from engine.pipeline.stages.common import (
    _get_nested,
    _load_yaml,
    _locate_tool,
    _resolve_delivery_backend,
    _run_subprocess,
    _work_dir,
    _write_json,
)
from engine.renderers.ffmpeg.audio_mixer import mix_audio_tracks
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso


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
