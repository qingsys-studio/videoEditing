"""Run 隔离存储层：将单次执行产物收口到 production/runs/<run_id>/，消除跨次脏数据污染。

布局规范：
- 用户持久化资产（跨 Run 保留）：
  - <workspace>/media/、media-manifest.yaml、product-info.md
  - <workspace>/video-workflow/production/brief.yaml（工作区最新配置模板）
  - <workspace>/video-workflow/production/director-chat.json
  - <workspace>/video-workflow/production/current-run.json（指向当前活跃 run_id）
- 单次执行隔离产物（按 run_id 彻底隔离）：
  - <workspace>/video-workflow/production/runs/<run_id>/
      run-manifest.json
      config-snapshot.yaml      # 锁定当次 LLM / 风格 / 画幅 / TTS 配置
      brief.snapshot.yaml       # 当次不可变 Brief 快照
      pipeline-state.json       # 唯一状态机状态文件
      media-audit.json          # Stage 1 产出（不再回写 brief.snapshot.yaml）
      blueprint.yaml            # Stage 2 产出（审批后保持只读）
      timeline-aligned.yaml     # Stage 2.5 音频对齐派生蓝图（不篡改 blueprint.yaml）
      narration.wav / tts-narration.wav
      canonical-subtitle-cues.json
      sfx-cues.json
      rendered-graphics/
      generated-scenes/
      _ffmpeg_work/
      final-output/
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import copy
import time
import uuid

from engine.contracts.run_models import RunManifest, utc_now_iso
from engine.storage.atomic_io import (
    atomic_write_json,
    atomic_write_yaml,
    safe_read_json,
    safe_read_yaml,
)


def resolve_production_dir(workspace_root: Path) -> Path:
    """定位工作区内的标准 production 目录。"""
    return Path(workspace_root).resolve() / "video-workflow" / "production"


def resolve_runs_root(workspace_root: Path) -> Path:
    """定位所有隔离 Run 的根目录。"""
    return resolve_production_dir(workspace_root) / "runs"


def resolve_current_run_pointer(workspace_root: Path) -> Path:
    """定位指向当前活跃 run_id 的指针文件。"""
    return resolve_production_dir(workspace_root) / "current-run.json"


def generate_run_id() -> str:
    """生成全局唯一的单次运行 ID。"""
    ts = time.strftime("%Y%m%d-%H%M%S")
    return f"run-{ts}-{uuid.uuid4().hex[:6]}"


def get_current_run_id(workspace_root: Path) -> Optional[str]:
    """读取当前工作区活跃 run_id（不存在时返回 None）。"""
    ptr = resolve_current_run_pointer(workspace_root)
    doc = safe_read_json(ptr, default=None)
    if isinstance(doc, dict):
        rid = str(doc.get("run_id") or "").strip()
        if rid and (resolve_runs_root(workspace_root) / rid).is_dir():
            return rid
    return None


def resolve_active_run_dir(workspace_root: Path) -> Optional[Path]:
    """返回当前活跃 Run 的隔离目录；若尚未创建 Run 则返回 None。"""
    rid = get_current_run_id(workspace_root)
    if not rid:
        return None
    run_dir = resolve_runs_root(workspace_root) / rid
    return run_dir if run_dir.is_dir() else None


def resolve_effective_work_dir(workspace_root: Path, run_id: Optional[str] = None) -> Path:
    """返回当前生效的产物流水目录：存在 Run 时返回 runs/<run_id>/，旧工作区向后兼容返回 production/。"""
    if run_id:
        cand = resolve_runs_root(workspace_root) / run_id
        if cand.is_dir():
            return cand
    active = resolve_active_run_dir(workspace_root)
    if active is not None:
        return active
    return resolve_production_dir(workspace_root)


def create_run(
    workspace_root: Path,
    workflow_root: Path,
    brief: Dict[str, Any],
    config_snapshot: Optional[Dict[str, Any]] = None,
    reason: str = "new_run",
    run_id: Optional[str] = None,
) -> RunManifest:
    """创建全新的隔离 Run 目录、锁定不可变配置与 Brief 快照并更新 current-run.json 指针。"""
    ws = Path(workspace_root).resolve()
    rid = (run_id or generate_run_id()).strip()
    run_dir = resolve_runs_root(ws) / rid
    run_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("rendered-graphics", "generated-scenes", "_ffmpeg_work", "final-output"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)

    brief_copy = copy.deepcopy(brief or {})
    brief_snap_path = run_dir / "brief.snapshot.yaml"
    atomic_write_yaml(brief_snap_path, brief_copy)

    cfg_snap_path = run_dir / "config-snapshot.yaml"
    cfg_payload = copy.deepcopy(config_snapshot or {})
    cfg_payload.setdefault("locked_at", utc_now_iso())
    cfg_payload.setdefault("run_id", rid)
    cfg_payload.setdefault("workflow_root", str(Path(workflow_root).resolve()))
    atomic_write_yaml(cfg_snap_path, cfg_payload)

    manifest = RunManifest(
        run_id=rid,
        workspace_root=str(ws),
        run_dir=str(run_dir),
        created_at=utc_now_iso(),
        style_id=str(((brief_copy.get("editing") or {}).get("skill")) or "product-launch-kinetic"),
        production_id=str(((brief_copy.get("production") or {}).get("id")) or ws.name),
        reason=reason,
        brief_snapshot_path=str(brief_snap_path),
        config_snapshot_path=str(cfg_snap_path),
    )
    atomic_write_json(run_dir / "run-manifest.json", manifest.to_dict())
    atomic_write_json(
        resolve_current_run_pointer(ws),
        {
            "run_id": rid,
            "run_dir": str(run_dir),
            "updated_at": utc_now_iso(),
            "reason": reason,
        },
    )
    return manifest


def list_runs(workspace_root: Path, limit: int = 20) -> List[Dict[str, Any]]:
    """按创建时间倒序列出工作区历史 Run 摘要。"""
    runs_root = resolve_runs_root(workspace_root)
    if not runs_root.is_dir():
        return []
    items: List[Dict[str, Any]] = []
    for d in sorted(runs_root.iterdir(), key=lambda p: p.name, reverse=True):
        if not d.is_dir():
            continue
        manifest = safe_read_json(d / "run-manifest.json", default=None)
        if isinstance(manifest, dict):
            items.append(manifest)
        if len(items) >= limit:
            break
    return items


def load_effective_blueprint(run_dir: Path) -> Optional[Dict[str, Any]]:
    """统一读取生效蓝图：优先 timeline-aligned.yaml（Stage 2.5 派生），其次只读 blueprint.yaml，兼容 edit-blueprint.yaml。"""
    for name in ("timeline-aligned.yaml", "blueprint.yaml", "edit-blueprint.yaml"):
        cand = run_dir / name
        if cand.is_file():
            data = safe_read_yaml(cand, default=None)
            if isinstance(data, dict):
                return data
    return None


def save_approved_blueprint(run_dir: Path, blueprint: Dict[str, Any]) -> Path:
    """持久化 Stage 2 蓝图至 blueprint.yaml（同时向后兼容镜像写入 edit-blueprint.yaml）。"""
    bp_path = run_dir / "blueprint.yaml"
    atomic_write_yaml(bp_path, blueprint)
    # 兼容仍读取 edit-blueprint.yaml 的既有工具脚本
    legacy_path = run_dir / "edit-blueprint.yaml"
    if legacy_path != bp_path:
        atomic_write_yaml(legacy_path, blueprint)
    return bp_path


def save_aligned_timeline(run_dir: Path, aligned_blueprint: Dict[str, Any]) -> Path:
    """Stage 2.5 将音频对齐后的时间轴写入独立的 timeline-aligned.yaml，绝不原位篡改 blueprint.yaml。"""
    aligned_path = run_dir / "timeline-aligned.yaml"
    atomic_write_yaml(aligned_path, aligned_blueprint)
    return aligned_path


def archive_legacy_blueprint(workspace_root: Path) -> Optional[Path]:
    """将工作区 production/ 下遗留的裸 edit-blueprint.yaml 重命名归档为 .bak，杜绝旧数据污染。"""
    prod = resolve_production_dir(workspace_root)
    bp_path = prod / "edit-blueprint.yaml"
    if not bp_path.is_file():
        return None
    ts = time.strftime("%Y%m%d-%H%M%S")
    bak_path = prod / f"edit-blueprint.{ts}.bak"
    idx = 1
    while bak_path.exists():
        bak_path = prod / f"edit-blueprint.{ts}-{idx}.bak"
        idx += 1
    bp_path.replace(bak_path)
    return bak_path
