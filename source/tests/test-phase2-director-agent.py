#!/usr/bin/env python3
"""Phase 2 AI 导演秘书内核（engine/agent/ + 流式提案门控）专项单元测试。

覆盖：
1. 流式 SSE 思考 + 正文 + 只读工具 + 提案工具多步编排；
2. AbortRegistry 实时中断流式生成不留脏状态；
3. @S01 / @shot1.png / @anime-cel-kinetic 词法白名单解析与非法引用过滤；
4. AI 生成 propose_plan 期间绝不自动修改 brief.yaml 或启动流水线，仅在 /proposals/<id>/confirm 后才经 CommandBus 真实执行；
5. 非 WAITING_APPROVAL 态强行调用 propose_render 被工具层拦截；
6. /api/chat/truncate 编辑截断正确清理后续消息并将关联 PENDING 提案置为 EXPIRED。
"""

from __future__ import annotations

from pathlib import Path
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zlib

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.agent.context_builder import resolve_mentions  # noqa: E402
from engine.agent.director_service import DirectorAgentService  # noqa: E402
from engine.agent.llm_client import AbortRegistry, StreamEvent  # noqa: E402
from engine.agent.proposal_store import PROPOSAL_CONFIRMED, PROPOSAL_EXPIRED, PROPOSAL_PENDING, get_proposal  # noqa: E402
from engine.agent.tools import execute_director_tool  # noqa: E402
from engine.server import create_studio_server  # noqa: E402
from engine.storage.atomic_io import safe_read_yaml  # noqa: E402
from engine.storage.run_store import resolve_production_dir, save_approved_blueprint  # noqa: E402


def _write_png(path: Path, width: int, height: int) -> None:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"\x00" + b"\x18\x28\x38" * width
    idat = zlib.compress(raw * height)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b""))


class TestPhase2DirectorAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media_dir = self.root / "media"
        self.media_dir.mkdir()
        _write_png(self.media_dir / "shot1.png", 1920, 1080)
        self.ws_dir = self.root / "workspace"

        self.server, self.ctx = create_studio_server(workflow_root=WORKFLOW_ROOT, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

        self._post_json("/api/workspace/open", {"workspace_root": str(self.ws_dir), "media_dir": str(self.media_dir)})

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _post_json(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_mentions_whitelist_and_invalid_filter(self) -> None:
        """验证 @S01 / @shot1.png / @anime-cel-kinetic 白名单解析与非法引用自动过滤。"""
        save_approved_blueprint(
            resolve_production_dir(self.ws_dir),
            {
                "version": 1,
                "beats": [{"beat_id": "B01", "duration_sec": 2.0}],
                "assembly_plan": {"shots": [{"shot_id": "S01", "beat_id": "B01", "duration_sec": 2.0}]},
            },
        )
        resolved, ignored = resolve_mentions(
            "把 @S01 换成 @anime-cel-kinetic 并展示 @shot1.png，忽略 @ghost_token",
            self.ws_dir,
            WORKFLOW_ROOT,
        )
        kinds = {m.token: m.kind for m in resolved}
        self.assertEqual(kinds.get("@S01"), "shot")
        self.assertEqual(kinds.get("@anime-cel-kinetic"), "fx_style")
        self.assertEqual(kinds.get("@shot1.png"), "media")
        self.assertIn("@ghost_token", ignored)

    def test_render_proposal_blocked_when_not_waiting_approval(self) -> None:
        """非 WAITING_APPROVAL 态下调用 propose_render 必须被工具层拦截拒绝。"""
        res = execute_director_tool("propose_render", {"note": "直接渲染"}, ws=self.ws_dir, workflow_root=WORKFLOW_ROOT)
        self.assertFalse(res.ok)
        self.assertIsNone(res.proposal)
        self.assertTrue(res.output.get("rejected"))

    def test_stream_proposal_gate_confirm_and_truncate(self) -> None:
        """验证：流式思考+只读工具+提案生成 -> 绝不提前改 brief -> 仅在 /confirm 后经 CommandBus 执行 -> /truncate 作废后续提案。"""
        round_counter = {"n": 0}

        def _mock_stream(messages, tools):
            round_counter["n"] += 1
            if round_counter["n"] == 1:
                yield StreamEvent("thinking_delta", "先只读查看可用风格并生成方案提案。")
                yield StreamEvent(
                    "tool_calls",
                    tool_calls=[
                        {"id": "c1", "type": "function", "function": {"name": "list_available_styles", "arguments": "{}"}},
                        {
                            "id": "c2",
                            "type": "function",
                            "function": {
                                "name": "propose_plan",
                                "arguments": json.dumps(
                                    {"goal": "20秒二次元宣发片", "duration_sec": 20, "fx_styles": ["anime-cel-kinetic"]},
                                    ensure_ascii=False,
                                ),
                            },
                        },
                    ],
                )
                yield StreamEvent("done")
            else:
                yield StreamEvent("content_delta", "已为你拟定 20 秒二次元宣发方案，请点击下方提案卡片确认执行。")
                yield StreamEvent("done")

        # 注入自定义流式 Mock 服务
        setattr(self.ctx, "_director_agent", DirectorAgentService(WORKFLOW_ROOT, mock_stream_provider=_mock_stream))

        # 1. 调用 /api/chat/stream
        req = urllib.request.Request(
            f"{self.base_url}/api/chat/stream",
            data=json.dumps({"message": "用二次元风格做一条20秒片子"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        events = []
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw_sse = resp.read().decode("utf-8")
        for block in raw_sse.strip().split("\n\n"):
            ev_name, data_str = "", ""
            for ln in block.splitlines():
                if ln.startswith("event:"):
                    ev_name = ln[6:].strip()
                elif ln.startswith("data:"):
                    data_str = ln[5:].strip()
            if ev_name:
                events.append((ev_name, json.loads(data_str)))

        ev_names = [e[0] for e in events]
        self.assertIn("stream_meta", ev_names)
        self.assertIn("thinking_delta", ev_names)
        self.assertIn("proposal", ev_names)
        self.assertIn("content_delta", ev_names)
        self.assertIn("done", ev_names)

        # 2. 确认此时 brief.yaml 尚未被 AI 偷偷修改（严格零副作用！）
        brief_before = safe_read_yaml(resolve_production_dir(self.ws_dir) / "brief.yaml", default={})
        self.assertNotEqual((brief_before.get("editing") or {}).get("fx_styles"), ["anime-cel-kinetic"])

        prop = next(d for k, d in events if k == "proposal")
        pid = prop["proposal_id"]
        self.assertEqual(get_proposal(self.ws_dir, pid)["status"], PROPOSAL_PENDING)

        # 3. 显式确认提案 -> 经 CommandBus 更新 brief 并启动新 Run（dry_run=True）
        os.environ["VEW_CHAT_SYNC_PLAN"] = "1"
        try:
            conf = self._post_json(f"/api/chat/proposals/{pid}/confirm", {"dry_run": True})
        finally:
            os.environ.pop("VEW_CHAT_SYNC_PLAN", None)

        self.assertTrue(conf["ok"])
        self.assertEqual(conf["proposal"]["status"], PROPOSAL_CONFIRMED)
        brief_after = safe_read_yaml(resolve_production_dir(self.ws_dir) / "brief.yaml", default={})
        self.assertEqual((brief_after.get("editing") or {}).get("fx_styles"), ["anime-cel-kinetic"])
        self.assertEqual(conf["workspace"]["pipeline_state"]["status"], "WAITING_APPROVAL")

        # 4. 再发起一条带 PENDING 提案的消息并测试 /api/chat/truncate 截断作废
        round_counter["n"] = 0
        chat2 = self._post_json("/api/chat", {"message": "再帮我生成第二个待删提案"})
        prop2_id = chat2["reply"]["proposals"][0]["proposal_id"]
        self.assertEqual(get_proposal(self.ws_dir, prop2_id)["status"], PROPOSAL_PENDING)

        user_msg2_id = next(m["id"] for m in chat2["workspace"]["chat_history"] if m.get("content") == "再帮我生成第二个待删提案")
        trunc = self._post_json("/api/chat/truncate", {"message_id": user_msg2_id})
        self.assertTrue(trunc["truncated"])
        self.assertGreaterEqual(trunc["expired_proposals"], 1)
        self.assertEqual(get_proposal(self.ws_dir, prop2_id)["status"], PROPOSAL_EXPIRED)

    def test_abort_registry_interrupts_stream_cleanly(self) -> None:
        """验证 AbortRegistry 在流式生成中途立即中断且不留脏状态。"""
        reg = AbortRegistry()

        def _slow_stream(messages, tools):
            yield StreamEvent("content_delta", "第一段输出")
            time.sleep(0.15)
            yield StreamEvent("content_delta", "不该到达的第二段")
            yield StreamEvent("done")

        svc = DirectorAgentService(WORKFLOW_ROOT, abort_registry=reg, mock_stream_provider=_slow_stream)
        got_events = []
        for ev in svc.stream_turn(self.ws_dir, "长篇分析", stream_id="stm-abort-test"):
            got_events.append(ev["event"])
            if ev["event"] == "content_delta":
                reg.abort("stm-abort-test")

        self.assertIn("aborted", got_events)
        self.assertNotIn("done", got_events)
        self.assertFalse(reg.is_aborted("stm-abort-test"))  # finally 已释放


if __name__ == "__main__":
    unittest.main()
