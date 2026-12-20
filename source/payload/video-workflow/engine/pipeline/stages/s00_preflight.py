"""Stage 0: Preflight 预检。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.pipeline.stages.common import (
    _get_nested,
    _load_yaml,
    _locate_tool,
    _resolve_delivery_backend,
    _run_subprocess,
    _write_json,
)
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.style_registry import resolve_style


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
