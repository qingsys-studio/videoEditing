"""AI 导演秘书流式对话编排服务（多步只读工具循环 + 提案产出 + 对话落盘与编辑截断）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Sequence
import json
import time
import uuid

from engine.agent.context_builder import (
    build_director_context_block,
    load_system_prompt,
    resolve_mentions,
)
from engine.agent.llm_client import (
    DEFAULT_ABORT_REGISTRY,
    AbortRegistry,
    StreamAbortedError,
    StreamEvent,
    StreamingLLMClient,
)
from engine.agent.proposal_store import expire_proposals_by_ids, load_proposals
from engine.agent.tools import (
    PROPOSAL_TOOLS,
    execute_director_tool,
    get_director_tool_schemas,
)
from engine.contracts.run_models import utc_now_iso
from engine.llm_adapter import load_llm_config
from engine.storage.atomic_io import atomic_write_json, safe_read_json
from engine.storage.run_store import resolve_production_dir

MAX_TOOL_ROUNDS = 3


def load_chat_messages(ws: Path) -> List[Dict[str, Any]]:
    data = safe_read_json(resolve_production_dir(ws) / "director-chat.json", default=[])
    return data if isinstance(data, list) else []


def save_chat_messages(ws: Path, messages: List[Dict[str, Any]]) -> None:
    atomic_write_json(resolve_production_dir(ws) / "director-chat.json", messages)


def append_system_feedback(ws: Path, content: str, *, proposal_id: str = "", action: str = "system_feedback") -> Dict[str, Any]:
    """将 CommandBus 的真实执行回执作为系统反馈消息追加落盘至对话流。"""
    history = load_chat_messages(ws)
    msg: Dict[str, Any] = {
        "id": f"sys-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}",
        "role": "assistant",
        "content": content,
        "action": action,
        "proposal_id": proposal_id,
        "timestamp": utc_now_iso(),
    }
    history.append(msg)
    save_chat_messages(ws, history)
    return msg


def hydrate_chat_with_proposals(ws: Path) -> List[Dict[str, Any]]:
    """加载对话记录并将关联的 proposal_ids 实时水合为最新提案状态对象。"""
    messages = load_chat_messages(ws)
    prop_map = {
        str(p.get("proposal_id")): p for p in load_proposals(ws) if isinstance(p, dict) and p.get("proposal_id")
    }
    hydrated: List[Dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        item = dict(msg)
        pids = item.get("proposal_ids")
        if isinstance(pids, list) and pids:
            item["proposals"] = [prop_map[pid] for pid in pids if pid in prop_map]
        hydrated.append(item)
    return hydrated


def truncate_and_prepare_resend(ws: Path, message_id: str) -> Dict[str, Any]:
    """截断指定 message_id 及之后的全部历史消息，并将受影响的 PENDING 提案批量置为 EXPIRED。"""
    history = load_chat_messages(ws)
    cut_idx = -1
    for i, msg in enumerate(history):
        if isinstance(msg, dict) and msg.get("id") == message_id:
            cut_idx = i
            break
    if cut_idx < 0:
        raise ValueError(f"未找到指定的历史消息 ID: {message_id}")

    removed = history[cut_idx:]
    kept = history[:cut_idx]
    affected_pids: List[str] = []
    for msg in removed:
        if isinstance(msg, dict):
            for pid in msg.get("proposal_ids") or []:
                affected_pids.append(str(pid))

    expired_count = expire_proposals_by_ids(ws, affected_pids)
    save_chat_messages(ws, kept)
    return {
        "truncated": True,
        "removed_count": len(removed),
        "expired_proposals": expired_count,
        "remaining_messages": hydrate_chat_with_proposals(ws),
    }


class DirectorAgentService:
    """AI 导演秘书流式对话编排器（严格只读 + 提案生成，零状态写副作用）。"""

    def __init__(
        self,
        workflow_root: Path,
        abort_registry: Optional[AbortRegistry] = None,
        mock_stream_provider: Optional[Callable[[List[Dict[str, Any]], List[Dict[str, Any]]], Sequence[StreamEvent]]] = None,
    ) -> None:
        self.workflow_root = Path(workflow_root).resolve()
        self.abort_registry = abort_registry or DEFAULT_ABORT_REGISTRY
        self._mock_stream_provider = mock_stream_provider

    def abort_stream(self, stream_id: str) -> bool:
        return self.abort_registry.abort(stream_id)

    def stream_turn(
        self,
        ws: Path,
        user_text: str,
        *,
        stream_id: Optional[str] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """执行一轮流式 AI 导演对话，逐事件 yield 标准 SSE 字典负载。"""
        text = (user_text or "").strip()
        if not text:
            raise ValueError("消息内容不能为空")

        sid = (stream_id or f"stm-{uuid.uuid4().hex[:12]}").strip()
        self.abort_registry.create(sid)

        # 1. 立即落盘用户消息
        history = load_chat_messages(ws)
        user_msg_id = f"u-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}"
        mentions, ignored_mentions = resolve_mentions(text, ws, self.workflow_root)
        user_msg: Dict[str, Any] = {
            "id": user_msg_id,
            "role": "user",
            "content": text,
            "mentions": [m.token for m in mentions],
            "timestamp": utc_now_iso(),
        }
        history.append(user_msg)
        save_chat_messages(ws, history)

        yield {
            "event": "stream_meta",
            "data": {
                "stream_id": sid,
                "user_message": user_msg,
                "resolved_mentions": [
                    {"token": m.token, "kind": m.kind, "target_id": m.target_id, "summary": m.summary}
                    for m in mentions
                ],
                "ignored_mentions": ignored_mentions,
            },
        }

        llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
        if not llm_cfg.api_key and self._mock_stream_provider is None:
            reply_msg = {
                "id": f"a-{int(time.time() * 1000)}",
                "role": "assistant",
                "content": "当前尚未配置大语言模型（LLM API Key），请点击右上角「LLM 未配置 · 点击设置」完成配置。",
                "action": "llm_required",
                "timestamp": utc_now_iso(),
            }
            history.append(reply_msg)
            save_chat_messages(ws, history)
            yield {"event": "content_delta", "data": {"text": reply_msg["content"]}}
            yield {"event": "done", "data": {"stream_id": sid, "message": reply_msg}}
            self.abort_registry.release(sid)
            return

        client = StreamingLLMClient(
            config=llm_cfg,
            abort_registry=self.abort_registry,
            mock_stream_provider=self._mock_stream_provider,
        )
        system_prompt = load_system_prompt(self.workflow_root) + "\n\n" + build_director_context_block(
            ws, self.workflow_root, mentions=mentions
        )
        llm_messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for h in history[-10:]:
            role = h.get("role")
            content = str(h.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                llm_messages.append({"role": role, "content": content[:1200]})

        tool_schemas = get_director_tool_schemas()
        thinking_parts: List[str] = []
        content_parts: List[str] = []
        created_proposals: List[Dict[str, Any]] = []
        created_decisions: List[Dict[str, Any]] = []

        try:
            for _round in range(MAX_TOOL_ROUNDS):
                round_content: List[str] = []
                round_tool_calls: List[Dict[str, Any]] = []

                for ev in client.stream_chat(llm_messages, tools=tool_schemas, stream_id=sid):
                    if ev.kind == "thinking_delta" and ev.text:
                        thinking_parts.append(ev.text)
                        yield {"event": "thinking_delta", "data": {"text": ev.text}}
                    elif ev.kind == "content_delta" and ev.text:
                        round_content.append(ev.text)
                        content_parts.append(ev.text)
                        yield {"event": "content_delta", "data": {"text": ev.text}}
                    elif ev.kind == "tool_calls" and ev.tool_calls:
                        round_tool_calls = ev.tool_calls

                if not round_tool_calls:
                    break

                llm_messages.append(
                    {
                        "role": "assistant",
                        "content": "".join(round_content),
                        "tool_calls": round_tool_calls,
                    }
                )

                has_proposal_in_round = False
                for tc in round_tool_calls:
                    fn_obj = tc.get("function") or {}
                    t_name = str(fn_obj.get("name") or "").strip()
                    raw_args = str(fn_obj.get("arguments") or "{}")
                    try:
                        parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                    except json.JSONDecodeError:
                        parsed_args = {}

                    yield {"event": "tool_status", "data": {"tool": t_name, "status": "running"}}
                    res = execute_director_tool(t_name, parsed_args, ws=ws, workflow_root=self.workflow_root)
                    yield {"event": "tool_status", "data": {"tool": t_name, "status": "done" if res.ok else "rejected"}}

                    if res.proposal is not None:
                        has_proposal_in_round = True
                        created_proposals.append(res.proposal)
                        yield {"event": "proposal", "data": res.proposal}

                    if res.decision_menu is not None:
                        has_proposal_in_round = True
                        created_decisions.append(res.decision_menu)
                        yield {"event": "decision_menu", "data": res.decision_menu}

                    llm_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": str(tc.get("id") or f"call-{uuid.uuid4().hex[:8]}"),
                            "name": t_name,
                            "content": json.dumps(res.output, ensure_ascii=False),
                        }
                    )

                # 若本轮已生成提案且模型已给出说明文案，继续一轮让模型基于工具结果收尾（最多 3 轮）
                if has_proposal_in_round and _round == MAX_TOOL_ROUNDS - 1:
                    break

            final_content = "".join(content_parts).strip()
            if not final_content and created_decisions:
                final_content = "请从下方菜单中选择你偏好的方案，或直接输入补充说明："
                yield {"event": "content_delta", "data": {"text": final_content}}
            elif not final_content and created_proposals:
                final_content = "已为你生成操作提案卡片，请核对参数后点击「确认执行」。"
                yield {"event": "content_delta", "data": {"text": final_content}}

            assistant_msg: Dict[str, Any] = {
                "id": f"a-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}",
                "role": "assistant",
                "content": final_content,
                "reasoning_text": "".join(thinking_parts).strip(),
                "proposal_ids": [p["proposal_id"] for p in created_proposals],
                "proposals": created_proposals,
                "decision_menus": created_decisions,
                "action": "decision_requested" if created_decisions else ("proposal_created" if created_proposals else "reply"),
                "timestamp": utc_now_iso(),
            }
            # 落盘只保存轻量 proposal_ids，避免重复膨胀
            persisted_msg = {k: v for k, v in assistant_msg.items() if k != "proposals"}
            latest_history = load_chat_messages(ws)
            latest_history.append(persisted_msg)
            save_chat_messages(ws, latest_history)
            yield {"event": "done", "data": {"stream_id": sid, "message": assistant_msg}}

        except StreamAbortedError:
            partial_content = "".join(content_parts).strip()
            partial_thinking = "".join(thinking_parts).strip()
            if partial_content or partial_thinking or created_proposals:
                aborted_msg: Dict[str, Any] = {
                    "id": f"a-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}",
                    "role": "assistant",
                    "content": (partial_content + "\n\n*(已停止生成)*").strip(),
                    "reasoning_text": partial_thinking,
                    "proposal_ids": [p["proposal_id"] for p in created_proposals],
                    "action": "aborted",
                    "timestamp": utc_now_iso(),
                }
                latest_history = load_chat_messages(ws)
                latest_history.append(aborted_msg)
                save_chat_messages(ws, latest_history)
            yield {"event": "aborted", "data": {"stream_id": sid, "message": "已停止生成"}}
        except Exception as exc:  # noqa: BLE001
            yield {"event": "error", "data": {"stream_id": sid, "error": str(exc)}}
        finally:
            self.abort_registry.release(sid)
