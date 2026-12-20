"""Stage 2.5: TTS 神经语音合成与时间轴对齐。"""

from __future__ import annotations

from typing import Any, Dict

from engine.pipeline.stages.common import _load_yaml, _work_dir
from engine.state_machine import STAGE_COMPLETED, STAGE_SKIPPED, PipelineContext, StageResult
from engine.storage.atomic_io import atomic_write_json
from engine.storage.run_store import load_effective_blueprint
from engine.tts_synthesizer import run_tts_and_timeline_align


def _build_silent_visual_cues(bp: Dict[str, Any]) -> Dict[str, Any]:
    """无口播纯音乐节拍大片模式：按规划镜头时长生成视觉金句字幕时间片，不生成人声。"""
    beats = {str(b.get("beat_id") or ""): str(b.get("narration_text") or "").strip() for b in (bp.get("beats") or []) if isinstance(b, dict)}
    shots = ((bp.get("assembly_plan") or {}).get("shots") or [])
    cues = []
    cursor = 0.0
    for idx, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        dur = max(0.8, float(sh.get("timeline_duration_sec") or sh.get("duration_sec") or 3.0))
        txt = beats.get(str(sh.get("beat_id") or ""), "")
        if txt:
            st = round(cursor + 0.12, 3)
            ed = round(cursor + max(0.6, dur - 0.18), 3)
            span = max(0.2, ed - st)
            chars = list(txt)
            words = []
            if chars:
                step = span / len(chars)
                for ci, ch in enumerate(chars):
                    words.append({"text": ch, "start": round(st + ci * step, 3), "end": round(st + (ci + 1) * step, 3)})
            cues.append({
                "cue_id": f"C{idx + 1:02d}",
                "start": st,
                "end": ed,
                "start_sec": st,
                "end_sec": ed,
                "text": txt,
                "words": words,
            })
        cursor += dur
    return {
        "version": 1,
        "meta": {"status": "OK", "schema_version": 1, "cue_count": len(cues), "source": "music_driven_visual_only"},
        "source": "music_driven_visual_only",
        "cues": cues,
    }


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
    work_dir = _work_dir(ctx)
    bp = load_effective_blueprint(work_dir)
    if not bp:
        return StageResult(status=STAGE_SKIPPED, summary="未找到蓝图文件，跳过 TTS 对齐")

    voice_mode = str(((brief.get("audio") or {}).get("voice_mode")) or "tts").strip().lower()
    if voice_mode == "none":
        cues_path = work_dir / "canonical-subtitle-cues.json"
        cues_obj = _build_silent_visual_cues(bp)
        atomic_write_json(cues_path, cues_obj)
        return StageResult(
            status=STAGE_COMPLETED,
            summary=f"已启用「无口播 · 纯音乐节拍大片」模式（跳过 AI 旁白，保留 {len(cues_obj['cues'])} 条视觉字幕）",
            artifacts=[str(cues_path)],
            details={"engine_used": "music_only_no_voice", "voiced_beats": 0},
        )

    tts_res = run_tts_and_timeline_align(
        workspace_root=ctx.workspace_root,
        brief=brief,
        blueprint=bp,
        run_dir=work_dir,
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
