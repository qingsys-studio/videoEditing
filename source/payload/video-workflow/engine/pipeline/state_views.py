"""状态机视图摘要与契约文件哈希快照辅助函数。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.contracts.run_models import (
    PIPELINE_STAGES,
    STAGE_COMPLETED,
    STAGE_SKIPPED,
    STATE_SCHEMA_VERSION,
    STATUS_IDLE,
)
from engine.storage.atomic_io import sha256_file


def snapshot_contracts(target_dir: Path, prod_dir: Path) -> Dict[str, Optional[str]]:
    """计算关键契约文件的 SHA256 快照。"""
    keys = (
        "brief.snapshot.yaml",
        "brief.yaml",
        "media-audit.json",
        "blueprint.yaml",
        "timeline-aligned.yaml",
        "edit-blueprint.yaml",
        "capability-resolution.yaml",
        "final-render-contract.json",
    )
    out: Dict[str, Optional[str]] = {}
    for name in keys:
        cand = target_dir / name
        if not cand.is_file() and prod_dir != target_dir:
            cand = prod_dir / name
        out[name] = sha256_file(cand)
    return out


def build_status_summary(state: Dict[str, Any], workspace_root: Path, run_id: str) -> Dict[str, Any]:
    """将持久化状态字典格式化为供 CLI 与前端消费的标准化状态视图。"""
    stages_map = state["stages"]
    ordered_stages: List[Dict[str, Any]] = []
    done_count = 0
    for name in PIPELINE_STAGES:
        rec = stages_map[name]
        if rec["status"] in (STAGE_COMPLETED, STAGE_SKIPPED):
            done_count += 1
        ordered_stages.append(
            {
                "name": name,
                "status": rec["status"],
                "duration_ms": rec["duration_ms"],
                "summary": rec["summary"],
                "artifacts": rec["artifacts"],
                "artifact_sha256": rec["artifact_sha256"],
                "error": (
                    {
                        "error_type": rec["error"]["error_type"],
                        "message": rec["error"]["message"],
                        "failed_at": rec["error"]["failed_at"],
                    }
                    if rec.get("error")
                    else None
                ),
            }
        )
    total = len(PIPELINE_STAGES)
    return {
        "schema_version": state.get("schema_version", STATE_SCHEMA_VERSION),
        "run_id": state.get("run_id") or run_id,
        "state_rev": int(state.get("state_rev") or 1),
        "production_id": state.get("production_id", ""),
        "workspace_root": state.get("workspace_root", str(workspace_root)),
        "style_id": state.get("style_id", ""),
        "status": state.get("status", STATUS_IDLE),
        "current_stage": state.get("current_stage"),
        "awaiting_approval_stage": state.get("awaiting_approval_stage"),
        "pause_after": state.get("pause_after"),
        "dry_run": state.get("dry_run", False),
        "progress": {
            "completed": done_count,
            "total": total,
            "percent": round((done_count / total) * 100, 1) if total else 0.0,
        },
        "updated_at": state.get("updated_at"),
        "approvals": state.get("approvals", []),
        "last_error": state.get("last_error"),
        "snapshots": state.get("snapshots", {}),
        "stages": ordered_stages,
    }
