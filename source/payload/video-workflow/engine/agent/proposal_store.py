"""提案状态持久化存储（director-proposals.json）：管理 PENDING/CONFIRMED/REJECTED/EXPIRED/FAILED 与版本防过期。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from engine.contracts.run_models import utc_now_iso
from engine.storage.atomic_io import atomic_write_json, safe_read_json
from engine.storage.run_store import resolve_production_dir

PROPOSAL_PENDING = "PENDING"
PROPOSAL_CONFIRMED = "CONFIRMED"
PROPOSAL_REJECTED = "REJECTED"
PROPOSAL_EXPIRED = "EXPIRED"
PROPOSAL_FAILED = "FAILED"


@dataclass
class ActionProposal:
    """AI 导演产出的结构化操作提案（需用户显式点击确认后才派发至 CommandBus）。"""

    proposal_id: str
    tool_name: str
    title: str
    summary: str
    params: Dict[str, Any] = field(default_factory=dict)
    status: str = PROPOSAL_PENDING
    bound_run_id: str = ""
    bound_state_rev: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    result_message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _proposals_path(ws: Path) -> Path:
    return resolve_production_dir(ws) / "director-proposals.json"


def load_proposals(ws: Path) -> List[Dict[str, Any]]:
    data = safe_read_json(_proposals_path(ws), default=[])
    return data if isinstance(data, list) else []


def save_proposals(ws: Path, items: List[Dict[str, Any]]) -> None:
    atomic_write_json(_proposals_path(ws), items)


def create_proposal(
    ws: Path,
    *,
    tool_name: str,
    title: str,
    summary: str,
    params: Dict[str, Any],
    bound_run_id: str = "",
    bound_state_rev: int = 0,
) -> Dict[str, Any]:
    """创建并持久化一条 PENDING 提案。"""
    prop = ActionProposal(
        proposal_id=f"prop-{uuid.uuid4().hex[:10]}",
        tool_name=tool_name,
        title=title,
        summary=summary,
        params=dict(params or {}),
        status=PROPOSAL_PENDING,
        bound_run_id=bound_run_id,
        bound_state_rev=int(bound_state_rev or 0),
    ).to_dict()
    items = load_proposals(ws)
    items.append(prop)
    if len(items) > 100:
        items = items[-100:]
    save_proposals(ws, items)
    return prop


def get_proposal(ws: Path, proposal_id: str) -> Optional[Dict[str, Any]]:
    for item in load_proposals(ws):
        if isinstance(item, dict) and item.get("proposal_id") == proposal_id:
            return item
    return None


def update_proposal_status(
    ws: Path,
    proposal_id: str,
    *,
    status: str,
    result_message: str = "",
) -> Optional[Dict[str, Any]]:
    items = load_proposals(ws)
    updated: Optional[Dict[str, Any]] = None
    for item in items:
        if isinstance(item, dict) and item.get("proposal_id") == proposal_id:
            item["status"] = status
            item["updated_at"] = utc_now_iso()
            if result_message:
                item["result_message"] = result_message
            updated = item
            break
    if updated is not None:
        save_proposals(ws, items)
    return updated


def validate_proposal_freshness(
    proposal: Dict[str, Any],
    *,
    current_run_id: str,
    current_state_rev: int,
) -> Optional[str]:
    """校验提案是否仍处于可确认状态；若已过期或已处理则返回拒绝原因，合法返回 None。"""
    st = str(proposal.get("status") or "")
    if st != PROPOSAL_PENDING:
        return f"该提案当前状态为 {st}，不可重复执行。"

    tool = str(proposal.get("tool_name") or "")
    # 对依赖特定 Run 版本的提案（改分镜、放行渲染、单镜重渲）严格校验 run_id 与 state_rev
    if tool in ("propose_shot_patch", "propose_render", "propose_rerender_shot"):
        bound_rid = str(proposal.get("bound_run_id") or "")
        bound_rev = int(proposal.get("bound_state_rev") or 0)
        if bound_rid and current_run_id and bound_rid != current_run_id:
            return f"该提案绑定于旧任务 ({bound_rid})，当前活跃任务已切换为 ({current_run_id})，提案已自动过期。"
        if bound_rev > 0 and current_state_rev > bound_rev:
            return f"流水线状态已推进（rev {bound_rev} → {current_state_rev}），该提案已过期，请重新生成。"
    return None


def expire_proposals_by_ids(ws: Path, proposal_ids: List[str], reason: str = "因编辑截断历史消息已作废") -> int:
    """将指定 ID 列表中仍为 PENDING 的提案批量标为 EXPIRED。"""
    if not proposal_ids:
        return 0
    id_set = set(proposal_ids)
    items = load_proposals(ws)
    count = 0
    for item in items:
        if (
            isinstance(item, dict)
            and item.get("proposal_id") in id_set
            and item.get("status") == PROPOSAL_PENDING
        ):
            item["status"] = PROPOSAL_EXPIRED
            item["updated_at"] = utc_now_iso()
            item["result_message"] = reason
            count += 1
    if count > 0:
        save_proposals(ws, items)
    return count
