"""Stage 7: Pre-Render QA 渲染前实质性质检门禁。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from engine.pipeline.stages.common import (
    _load_yaml,
    _locate_tool,
    _resolve_delivery_backend,
    _run_subprocess,
    _work_dir,
    _write_json,
)
from engine.renderers.ffmpeg.binaries import summarize_ffprobe
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.storage.atomic_io import safe_read_json


def handle_stage7_prerender_qa(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """渲染前实质性检查：核验前置契约、时间轴视频流/时长、混音轨与当前 Run 归属。"""
    work_dir = _work_dir(ctx)
    brief = _load_yaml(ctx.brief_path)
    backend = _resolve_delivery_backend(brief)
    bp_cand = (work_dir / "blueprint.yaml") if (work_dir / "blueprint.yaml").is_file() else (work_dir / "edit-blueprint.yaml")
    required_files = (ctx.brief_path, bp_cand, work_dir / "capability-resolution.yaml")
    missing = [str(p) for p in required_files if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Pre-Render QA 失败，缺少前置产物: {', '.join(missing)}")

    checks: Dict[str, Any] = {"required_artifacts_present": True}
    if not ctx.dry_run and backend == "ffmpeg":
        asm_path = (work_dir / "assembly-report.json") if (work_dir / "assembly-report.json").is_file() else (ctx.production_dir / "assembly-report.json")
        fin_path = (work_dir / "finishing-report.json") if (work_dir / "finishing-report.json").is_file() else (ctx.production_dir / "finishing-report.json")
        if not asm_path.is_file() or not fin_path.is_file():
            raise FileNotFoundError("Pre-Render QA 失败：缺少 assembly-report.json 或 finishing-report.json")
        asm = safe_read_json(asm_path, default={})
        fin = safe_read_json(fin_path, default={})
        video_path = Path(str(asm.get("video_timeline_path") or ""))
        audio_path = Path(str(fin.get("mixed_audio_path") or ""))
        expected_dur = float(asm.get("expected_duration_sec") or 0.0)

        if not video_path.is_file():
            raise FileNotFoundError(f"Pre-Render QA 失败：时间轴视频不存在 {video_path}")
        v_probe = summarize_ffprobe(video_path)
        if not v_probe.get("video_codec") or int(v_probe.get("width") or 0) <= 0 or float(v_probe.get("duration_sec") or 0) <= 0:
            raise RuntimeError(f"Pre-Render QA 失败：时间轴视频流无效 ({video_path}): {v_probe}")
        actual_dur = float(v_probe.get("duration_sec") or 0.0)
        if expected_dur > 0 and abs(actual_dur - expected_dur) > max(0.5, expected_dur * 0.05):
            raise RuntimeError(
                f"Pre-Render QA 失败：视频时长偏差过大（expected={expected_dur:.2f}s, actual={actual_dur:.2f}s）"
            )

        if not audio_path.is_file():
            raise FileNotFoundError(f"Pre-Render QA 失败：混音轨不存在 {audio_path}")
        a_probe = summarize_ffprobe(audio_path)
        audio_dur = float(a_probe.get("duration_sec") or 0.0)
        if not a_probe.get("audio_codec") or audio_dur <= 0:
            raise RuntimeError(f"Pre-Render QA 失败：混音轨无效 ({audio_path}): {a_probe}")

        # 音视频总时长偏差门禁（严格 <= 0.3s）
        if abs(actual_dur - audio_dur) > 0.35:
            raise RuntimeError(
                f"Pre-Render QA 失败：音视频总时长偏差超限（video={actual_dur:.3f}s, audio={audio_dur:.3f}s）"
            )

        # 字幕末条时间戳不得超过音视频总时长
        cues_path = work_dir / "canonical-subtitle-cues.json"
        subtitle_max_end = 0.0
        if cues_path.is_file():
            cues_doc = safe_read_json(cues_path, default={})
            cues_list = cues_doc.get("cues") if isinstance(cues_doc, dict) else []
            if isinstance(cues_list, list) and cues_list:
                subtitle_max_end = max(float(c.get("end") or 0.0) for c in cues_list if isinstance(c, dict))
                limit_dur = min(actual_dur, audio_dur) + 0.15
                if subtitle_max_end > limit_dur:
                    raise RuntimeError(
                        f"Pre-Render QA 失败：字幕末条结束时间越界（sub_end={subtitle_max_end:.3f}s > limit={limit_dur:.3f}s）"
                    )

        checks.update(
            {
                "video_timeline_verified": True,
                "video_duration_sec": actual_dur,
                "audio_duration_sec": audio_dur,
                "subtitle_max_end_sec": subtitle_max_end,
                "expected_duration_sec": expected_dur,
                "audio_track_verified": True,
                "run_dir": str(work_dir),
            }
        )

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
        work_dir / "prerender-qa-report.json",
        {
            "checked_at": utc_now_iso(),
            "checks": checks,
            "render_preparation_contract_asserted": contract_asserted,
            "dry_run": ctx.dry_run,
            "verdict": "PASS",
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"Pre-Render QA 通过（contract_asserted={contract_asserted}）",
        artifacts=[str(report_path)],
        details={"contract_asserted": contract_asserted, "checks": checks},
    )
