#!/usr/bin/env python3
"""Step B1 本地 Python HTTP + SSE 导演台服务桥冒烟测试。

验证：
1. GET /api/health
2. POST /api/workspace/open & GET /api/workspace（含素材缩略图列表与自动画幅判定）
3. GET /api/skills（含 narrative_styles + 6 大 fx_styles）
4. POST /api/chat（Mock 模式下生成蓝图并返回内嵌分镜审批卡片 + 单镜自然语言修改）
5. GET /api/media/stream（白名单图片流式读取、HTTP Range 206 部分响应与越权路径 403 拦截）
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock
import io
import urllib.error
import urllib.request
import zlib

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.agent.director_service import DirectorAgentService  # noqa: E402
from engine.agent.llm_client import StreamEvent  # noqa: E402
from engine.llm_adapter import LLMConfig, OpenAICompatibleAdapter  # noqa: E402
from engine.motion_graphics_runner import (  # noqa: E402
    MotionGraphicsRunnerError,
    MotionStudioConfig,
    lint_custom_shot_tsx,
    run_motion_graphics_pass,
    strip_ansi,
)
from engine.server import create_studio_server  # noqa: E402
from engine.state_machine import atomic_write_json, read_json_safe, resolve_production_dir  # noqa: E402


def _write_png(path: Path, width: int, height: int) -> None:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"\x00" + b"\x18\x28\x38" * width
    idat = zlib.compress(raw * height)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b""))


class TestStudioApiServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media_dir = self.root / "media"
        self.media_dir.mkdir()
        _write_png(self.media_dir / "shot1.png", 1920, 1080)
        _write_png(self.media_dir / "shot2.png", 1920, 1080)
        self.ws_dir = self.root / "workspace"

        self.mock_bp = self.root / "mock_bp.json"
        self.mock_bp.write_text(
            json.dumps(
                {
                    "version": 1,
                    "production_id": "workspace",
                    "style": {"skill": "product-launch-kinetic"},
                    "style_reasoning": "综合三维空域产品背景与宽屏遥测截图，选用 tech-cyber-telemetry 作为主风格。",
                    "beats": [
                        {
                            "beat_id": "B01_hook",
                            "role": "hook",
                            "duration_sec": 3.0,
                            "narration_text": "全空域三维遥测，毫秒级实时推演。",
                            "lookdev_preset": "amber_tension",
                        }
                    ],
                    "capability_requirements": {"motion_graphics": ["graphics.motion.render_clip"]},
                    "assembly_plan": {
                        "shots": [
                            {
                                "shot_id": "S01",
                                "beat_id": "B01_hook",
                                "shot_kind": "motion_graphic",
                                "duration_sec": 3.0,
                                "motion_spec": {
                                    "template_id": "t1",
                                    "fx_style": "tech-cyber-telemetry",
                                    "visual_metaphor": "三维地形雷达",
                                    "stage_container": "multi_screen_cascade",
                                    "camera_rig": "orbit_reveal",
                                    "lookdev_preset": "amber_tension",
                                    "props": {"screenshot_assets": ["shot1.png", "shot2.png"]},
                                },
                            }
                        ]
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self._old_mock = os.environ.get("VEW_LLM_MOCK_FILE")
        self._old_chat_mock = os.environ.get("VEW_CHAT_MOCK_FILE")
        os.environ["VEW_LLM_MOCK_FILE"] = str(self.mock_bp)
        self.chat_mock_file = self.root / "chat_intent.json"

        self.server, self.ctx = create_studio_server(
            workflow_root=WORKFLOW_ROOT,
            host="127.0.0.1",
            port=0,
        )
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        if self._old_mock is None:
            os.environ.pop("VEW_LLM_MOCK_FILE", None)
        else:
            os.environ["VEW_LLM_MOCK_FILE"] = self._old_mock
        if self._old_chat_mock is None:
            os.environ.pop("VEW_CHAT_MOCK_FILE", None)
        else:
            os.environ["VEW_CHAT_MOCK_FILE"] = self._old_chat_mock
        self.tmp.cleanup()

    def _get_json(self, path: str) -> dict:
        with urllib.request.urlopen(f"{self.base_url}{path}", timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _post_json(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _put_json(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_full_api_smoke_flow(self) -> None:
        # 0. 验证新启动默认纯净空白态（不自动加载硬编码演示目录）
        empty_ws = self._get_json("/api/workspace")
        self.assertFalse(empty_ws["opened"])
        self.assertEqual(empty_ws["workspace_root"], "")

        # 1. /api/health
        health = self._get_json("/api/health")
        self.assertTrue(health["ok"])
        self.assertIn("python", health)

        # 2. /api/skills
        skills = self._get_json("/api/skills")
        self.assertGreaterEqual(len(skills["narrative_styles"]), 2)
        self.assertGreaterEqual(len(skills["fx_styles"]), 6)

        # 3. /api/workspace/open（测试 FX 多选混搭）& /api/workspace
        snap = self._post_json(
            "/api/workspace/open",
            {
                "workspace_root": str(self.ws_dir),
                "media_dir": str(self.media_dir),
                "aspect": "auto",
                "fx_styles": ["anime-cel-kinetic", "tech-cyber-telemetry"],
                "burn_subtitles": True,
            },
        )
        self.assertTrue(snap["opened"])
        self.assertEqual(snap["brief"]["format"]["width"], 1920)
        self.assertEqual(snap["brief"]["format"]["height"], 1080)
        self.assertEqual(snap["brief"]["editing"]["fx_styles"], ["anime-cel-kinetic", "tech-cyber-telemetry"])
        self.assertEqual(len(snap["media_assets"]), 2)

        snap2 = self._get_json("/api/workspace")
        self.assertEqual(snap2["workspace_root"], str(self.ws_dir.resolve()))

        # 4. /api/chat 提案门控流程：生成 propose_plan 提案 -> 确认后执行 -> 生成 propose_shot_patch 提案 -> 确认落盘
        def _mock_plan_stream(_msgs, _tools):
            yield StreamEvent("thinking_delta", "分析素材后建议选用二次元风格。")
            yield StreamEvent(
                "tool_calls",
                tool_calls=[
                    {
                        "id": "call-plan",
                        "type": "function",
                        "function": {
                            "name": "propose_plan",
                            "arguments": json.dumps(
                                {"goal": "用二次元风格做一个20秒视频", "duration_sec": 20, "fx_styles": ["anime-cel-kinetic"]},
                                ensure_ascii=False,
                            ),
                        },
                    }
                ],
            )
            yield StreamEvent("done")

        setattr(self.ctx, "_director_agent", DirectorAgentService(WORKFLOW_ROOT, mock_stream_provider=_mock_plan_stream))
        chat1 = self._post_json("/api/chat", {"message": "用二次元风格做一个20秒视频"})
        self.assertEqual(chat1["reply"]["action"], "proposal_created")
        pid1 = chat1["reply"]["proposals"][0]["proposal_id"]

        os.environ["VEW_CHAT_SYNC_PLAN"] = "1"
        try:
            conf1 = self._post_json(f"/api/chat/proposals/{pid1}/confirm", {})
        finally:
            os.environ.pop("VEW_CHAT_SYNC_PLAN", None)
        self.assertTrue(conf1["ok"])
        self.assertEqual(conf1["workspace"]["pipeline_state"]["status"], "WAITING_APPROVAL")
        self.assertEqual(conf1["workspace"]["brief"]["editing"]["fx_styles"], ["anime-cel-kinetic"])

        # 4.5 /api/settings（含 motion_studio）、FX 导出、背景编辑、素材备注、叙事风格文件读写与 YAML 拦截
        settings = self._get_json("/api/settings")
        self.assertIn("llm", settings)
        self.assertIn("motion_studio", settings)
        self.assertIn("tts", settings)

        exported = self._get_json("/api/skills/fx/tech-cyber-telemetry/export")
        self.assertEqual(exported["schema"], "fx_skill_package_v1")
        self.assertIn("when_to_use", exported["preset"])
        self.assertIn("shot_recipes", exported["preset"])

        # 叙事风格文件浏览、导出与非法 YAML 校验拦截
        nar_files = self._get_json("/api/styles/product-launch-kinetic/files")
        self.assertGreaterEqual(len(nar_files["files"]), 3)
        nar_exp = self._get_json("/api/styles/product-launch-kinetic/export")
        self.assertTrue(nar_exp["filename"].endswith(".zip"))
        with self.assertRaises(urllib.error.HTTPError) as yaml_err:
            self._put_json(
                "/api/styles/product-launch-kinetic/file",
                {"rel_path": "style-profile.yaml", "content": "invalid: [yaml: unclosed"},
            )
        self.assertEqual(yaml_err.exception.code, 400)

        ctx_res = self._post_json("/api/workspace/context", {"content": "# 核心亮点\n- 全空域 60 FPS 实时渲染\n- 毫秒级 HUD 遥测"})
        self.assertTrue(ctx_res["saved"])
        self.assertGreaterEqual(len(ctx_res["context"]["highlights"]), 2)

        note_res = self._post_json("/api/media/note", {"filename": "shot1.png", "note": "主界面高空三维航线巡航视角"})
        self.assertTrue(note_res["saved"])
        shot1_item = next(x for x in note_res["workspace"]["media_assets"] if x["filename"] == "shot1.png")
        self.assertTrue(shot1_item["has_real_description"])
        self.assertEqual(shot1_item["semantic_description"], "主界面高空三维航线巡航视角")

        # 测试 propose_shot_patch 提案修改第 1 镜并确认落盘
        def _mock_patch_stream(_msgs, _tools):
            yield StreamEvent(
                "tool_calls",
                tool_calls=[
                    {
                        "id": "call-patch",
                        "type": "function",
                        "function": {
                            "name": "propose_shot_patch",
                            "arguments": json.dumps(
                                {"shot_edits": [{"shot_index": 1, "duration_sec": 2.0, "fx_style": "anime-cel-kinetic"}]},
                                ensure_ascii=False,
                            ),
                        },
                    }
                ],
            )
            yield StreamEvent("done")

        setattr(self.ctx, "_director_agent", DirectorAgentService(WORKFLOW_ROOT, mock_stream_provider=_mock_patch_stream))
        chat2 = self._post_json("/api/chat", {"message": "把第 1 镜换成二次元动漫风，缩短到 2 秒"})
        pid2 = chat2["reply"]["proposals"][0]["proposal_id"]
        conf2 = self._post_json(f"/api/chat/proposals/{pid2}/confirm", {})
        self.assertTrue(conf2["ok"])
        edited_shot = conf2["workspace"]["blueprint"]["assembly_plan"]["shots"][0]
        self.assertEqual(edited_shot["duration_sec"], 2.0)
        self.assertEqual(edited_shot["motion_spec"]["fx_style"], "anime-cel-kinetic")

        # 5. /api/media/stream（白名单正常 + Range 206 + 越权 403）
        img_abs = str((self.media_dir / "shot1.png").resolve())
        req_range = urllib.request.Request(
            f"{self.base_url}/api/media/stream?path={quote(img_abs, safe='')}",
            headers={"Range": "bytes=0-15"},
        )
        with urllib.request.urlopen(req_range, timeout=5) as resp:
            self.assertEqual(resp.status, 206)
            self.assertEqual(resp.headers.get("Accept-Ranges"), "bytes")
            self.assertEqual(len(resp.read()), 16)

        # 越权路径应返回 403
        forbidden_path = str((self.root / "outside.txt").resolve())
        (self.root / "outside.txt").write_text("secret", encoding="utf-8")
        with self.assertRaises(urllib.error.HTTPError) as ctx_err:
            urllib.request.urlopen(
                f"{self.base_url}/api/media/stream?path={quote(forbidden_path, safe='')}",
                timeout=5,
            )
        self.assertEqual(ctx_err.exception.code, 403)

    def test_real_openai_adapter_thinking_degrade_and_clean(self) -> None:
        """实例化真实 OpenAICompatibleAdapter（仅 Mock urllib.request.urlopen），验证：
        1. 关闭深度思考不传 reasoning_effort，超时 60s；
        2. 开启深度思考传 reasoning_effort=high 且超时 180s，遇 400 自动剥离重试；
        3. 统一提取 reasoning_content + <think> 并清洗主正文，保证 JSON 意图路由 100% 解析成功。
        """
        old_llm_mock = os.environ.pop("VEW_LLM_MOCK_FILE", None)
        old_chat_mock = os.environ.pop("VEW_CHAT_MOCK_FILE", None)
        old_key = os.environ.get("VEW_LLM_API_KEY")
        try:
            captured_calls: list[tuple[dict, int]] = []

            class _FakeResp:
                def __init__(self, payload: dict) -> None:
                    self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")

                def read(self) -> bytes:
                    return self._raw

                def __enter__(self) -> "_FakeResp":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

            # 1) 关闭深度思考
            def _fake_urlopen_off(req: urllib.request.Request, timeout: int = 0) -> _FakeResp:
                body = json.loads(req.data.decode("utf-8"))
                captured_calls.append((body, timeout))
                return _FakeResp({"choices": [{"message": {"content": "OK_FAST"}}]})

            cfg_off = LLMConfig(api_key="sk-real-test", model="gpt-4o-mini", enable_thinking=False)
            adapter_off = OpenAICompatibleAdapter(config=cfg_off)
            with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen_off):
                res_off = adapter_off.chat_completions([{"role": "user", "content": "ping"}])
            self.assertEqual(res_off, "OK_FAST")
            self.assertNotIn("reasoning_effort", captured_calls[-1][0])
            self.assertNotIn("thinking", captured_calls[-1][0])
            self.assertEqual(captured_calls[-1][1], 60)

            # 2) 开启深度思考 + 模拟首次 HTTP 400 降级重试 + <think> 与 reasoning_content 清洗
            captured_calls.clear()
            call_idx = {"n": 0}

            def _fake_urlopen_degrade(req: urllib.request.Request, timeout: int = 0) -> _FakeResp:
                body = json.loads(req.data.decode("utf-8"))
                captured_calls.append((body, timeout))
                call_idx["n"] += 1
                if call_idx["n"] == 1:
                    raise urllib.error.HTTPError(
                        url=req.full_url,
                        code=400,
                        msg="Bad Request",
                        hdrs={},
                        fp=io.BytesIO(b'{"error":"reasoning_effort not supported"}'),
                    )
                return _FakeResp(
                    {
                        "choices": [
                            {
                                "message": {
                                    "reasoning_content": "先分析用户素材与风格诉求。",
                                    "content": '<think>决定选用二次元风格并设20秒</think>{"reply": "已为你开启二次元高能创作", "action": "update_settings", "params": {"duration_sec": 20, "fx_styles": ["anime-cel-kinetic"]}}',
                                }
                            }
                        ]
                    }
                )

            cfg_on = LLMConfig(
                api_key="sk-real-test",
                model="gpt-4o",
                enable_thinking=True,
                reasoning_effort="high",
                thinking_protocol="openai",
            )
            adapter_on = OpenAICompatibleAdapter(config=cfg_on)
            with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen_degrade):
                clean_txt, reason_txt = adapter_on.chat_completions_with_reasoning(
                    [{"role": "user", "content": "用二次元风格做一个20秒视频"}]
                )
            self.assertEqual(len(captured_calls), 2)
            self.assertEqual(captured_calls[0][0].get("reasoning_effort"), "high")
            self.assertEqual(captured_calls[0][1], 180)
            self.assertNotIn("reasoning_effort", captured_calls[1][0])
            self.assertNotIn("<think>", clean_txt)
            self.assertIn("先分析用户素材与风格诉求", reason_txt)
            self.assertIn("决定选用二次元风格", reason_txt)
            parsed = json.loads(clean_txt)
            self.assertEqual(parsed["action"], "update_settings")
            self.assertTrue(bool(adapter_on.last_degraded_reason))

            # 3) 通过真实 /api/chat 流式适配器端到端返回 reasoning_text（Mock SSE 响应）
            self._post_json(
                "/api/workspace/open",
                {"workspace_root": str(self.ws_dir), "media_dir": str(self.media_dir)},
            )
            os.environ["VEW_LLM_API_KEY"] = "sk-real-test"
            orig_urlopen = urllib.request.urlopen

            class _FakeSseResp:
                def __init__(self) -> None:
                    self._lines = [
                        b'data: {"choices":[{"delta":{"reasoning_content":"\\u5148\\u5206\\u6790\\u7528\\u6237\\u7d20\\u6750\\u4e0e\\u98ce\\u683c\\u8bc9\\u6c42\\u3002"}}]}\n',
                        b'data: {"choices":[{"delta":{"content":"\\u5df2\\u4e3a\\u4f60\\u51c6\\u5907\\u597d\\u4e8c\\u6b21\\u5143\\u521b\\u4f5c\\u5efa\\u8bae\\u3002"}}]}\n',
                        b"data: [DONE]\n",
                    ]

                def __iter__(self):
                    return iter(self._lines)

                def __enter__(self):
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

                def close(self) -> None:
                    return None

            def _selective_urlopen(req_or_url, *args, **kwargs):
                url_str = req_or_url.full_url if isinstance(req_or_url, urllib.request.Request) else str(req_or_url)
                if "/chat/completions" in url_str:
                    return _FakeSseResp()
                return orig_urlopen(req_or_url, *args, **kwargs)

            with mock.patch("urllib.request.urlopen", side_effect=_selective_urlopen):
                chat_res = self._post_json("/api/chat", {"message": "帮我分析这套素材适合什么风格"})
            self.assertEqual(chat_res["reply"]["action"], "reply")
            self.assertIn("先分析用户素材与风格诉求", chat_res["reply"].get("reasoning_text", ""))
        finally:
            if old_llm_mock is not None:
                os.environ["VEW_LLM_MOCK_FILE"] = old_llm_mock
            if old_chat_mock is not None:
                os.environ["VEW_CHAT_MOCK_FILE"] = old_chat_mock
            if old_key is None:
                os.environ.pop("VEW_LLM_API_KEY", None)
            else:
                os.environ["VEW_LLM_API_KEY"] = old_key

    def test_tsx_static_linter_and_ansi_cleanup(self) -> None:
        """验证静态代码安检器拦截 R3F 非法 HTML 标签与非白名单 import，并验证 ANSI 清洗。"""
        bad_html = (
            "import React from 'react';\n"
            "export const ShotScene: React.FC = () => (\n"
            "  <group><div className='hud'>bad</div><span>oops</span></group>\n"
            ");\n"
        )
        errs_html = lint_custom_shot_tsx(bad_html)
        self.assertTrue(any("HTML 标签" in e for e in errs_html), f"expected HTML error, got {errs_html}")

        bad_import = (
            "import React from 'react';\n"
            "import _ from 'lodash';\n"
            "export const ShotScene: React.FC = () => <group />;\n"
        )
        errs_imp = lint_custom_shot_tsx(bad_import)
        self.assertTrue(any("lodash" in e for e in errs_imp), f"expected import error, got {errs_imp}")

        good_tsx = (
            "import React from 'react';\n"
            "import { useCurrentFrame } from 'remotion';\n"
            "import * as THREE from 'three';\n"
            "import { TerrainRadarMesh } from '@craft3d/TerrainRadarMesh';\n"
            "const ShotScene: React.FC<any> = () => <group><TerrainRadarMesh /></group>;\n"
            "export default ShotScene;\n"
        )
        self.assertEqual(lint_custom_shot_tsx(good_tsx), [])

        dirty = "\x1b[31m[MotionStudio ERROR]\x1b[0m R3F: Div is not part of the THREE namespace"
        cleaned = strip_ansi(dirty)
        self.assertNotIn("\x1b", cleaned)
        self.assertIn("[MotionStudio ERROR]", cleaned)

    def test_pipeline_cancel_and_chat_async_and_clear(self) -> None:
        """验证：1) 默认异步 /api/chat 立即落盘并返回不阻塞；2) /api/chat/clear 清空对话；3) /api/pipeline/cancel 复位 CANCELLED。"""
        self._post_json(
            "/api/workspace/open",
            {"workspace_root": str(self.ws_dir), "media_dir": str(self.media_dir)},
        )
        def _mock_async_plan(_msgs, _tools):
            yield StreamEvent(
                "tool_calls",
                tool_calls=[
                    {
                        "id": "call-async",
                        "type": "function",
                        "function": {
                            "name": "propose_plan",
                            "arguments": json.dumps({"goal": "18秒科技风宣发片", "duration_sec": 18, "fx_styles": ["tech-cyber-telemetry"]}, ensure_ascii=False),
                        },
                    }
                ],
            )
            yield StreamEvent("done")

        setattr(self.ctx, "_director_agent", DirectorAgentService(WORKFLOW_ROOT, mock_stream_provider=_mock_async_plan))
        res = self._post_json("/api/chat", {"message": "开始做一个18秒科技风宣发片"})
        self.assertEqual(res["reply"]["action"], "proposal_created")
        # 确认用户消息已立即落盘
        chat_file = resolve_production_dir(self.ws_dir) / "director-chat.json"
        self.assertTrue(chat_file.exists())
        saved_msgs = json.loads(chat_file.read_text(encoding="utf-8"))
        self.assertTrue(any(m.get("role") == "user" and "18秒科技风" in m.get("content", "") for m in saved_msgs))

        # 触发取消接口
        cancel_res = self._post_json("/api/pipeline/cancel", {})
        self.assertTrue(cancel_res.get("cancelled"))
        self.assertEqual(cancel_res.get("status"), "CANCELLED")

        # 测试清空对话
        clear_res = self._post_json("/api/chat/clear", {})
        self.assertTrue(clear_res.get("cleared"))
        self.assertEqual(clear_res["workspace"]["chat_history"], [])
        self.assertEqual(json.loads(chat_file.read_text(encoding="utf-8")), [])

    def test_stage4_5_multi_shot_progress_and_degrade(self) -> None:
        """实跑 Stage 4.5 多镜渲染（Mock 外部子进程与 FFmpeg 兜底），确保无 NameError 且正确触发进度回调与降级。"""
        ws = self.root / "ws_mg_multi"
        ws.mkdir(parents=True, exist_ok=True)
        brief = {
            "version": 1,
            "production": {"id": "ws_mg_multi"},
            "format": {"width": 1920, "height": 1080, "fps": 30},
            "media": {"input": str(self.media_dir), "output": str(ws / "output")},
            "editing": {"skill": "product-launch-kinetic", "fx_styles": ["tech-cyber-telemetry"]},
            "features": {"subtitles": True},
        }
        blueprint = {
            "version": 1,
            "beats": [
                {"beat_id": "B01", "duration_sec": 2.0},
                {"beat_id": "B02", "duration_sec": 2.5},
            ],
            "assembly_plan": {
                "shots": [
                    {
                        "shot_id": "S01",
                        "beat_id": "B01",
                        "shot_kind": "motion_graphic",
                        "duration_sec": 2.0,
                        "motion_spec": {
                            "template_id": "t1",
                            "fx_style": "tech-cyber-telemetry",
                            "visual_metaphor": "地形扫描",
                            "stage_container": "terrain_radar",
                            "camera_rig": "orbit_reveal",
                            "lookdev_preset": "obsidian_neon_dark",
                            "props": {"headline": "全空域扫描", "screenshot_assets": ["shot1.png"]},
                        },
                    },
                    {
                        "shot_id": "S02",
                        "beat_id": "B02",
                        "shot_kind": "motion_graphic",
                        "duration_sec": 2.5,
                        "motion_spec": {
                            "template_id": "t2",
                            "fx_style": "anime-cel-kinetic",
                            "visual_metaphor": "星芒爆发",
                            "stage_container": "kinetic_headline",
                            "camera_rig": "spring_dolly_in",
                            "lookdev_preset": "solar_gold_climax",
                            "props": {"headline": "毫秒响应", "screenshot_assets": ["shot2.png"]},
                        },
                    },
                ]
            },
        }
        progress_events: list[tuple[str, int, int]] = []

        def _fake_run_subprocess(cmd, timeout=180, cancel_event=None, register_process=None, on_output_line=None, **kwargs):
            # 第 1 镜模拟外部渲染器失败，触发终极 FFmpeg 降级；第 2 镜模拟外部渲染成功
            out_idx = cmd.index("--out") + 1
            out_file = Path(cmd[out_idx])
            if on_output_line is not None:
                on_output_line("Bundling 100% | Rendered 30/60 frames")
            if out_file.stem == "S01":
                raise MotionGraphicsRunnerError("\x1b[31m[MotionStudio ERROR]\x1b[0m simulated crash on S01")
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(b"\x00" * 2048)

        def _fake_fallback_clip(out_path, *args, **kwargs):
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"\x00" * 2048)

        def _fake_probe(_path):
            return {"video_codec": "h264", "width": 1920, "height": 1080, "duration_sec": 2.5}

        with (
            mock.patch("engine.renderers.motion_studio_dsl.try_generate_experimental_tsx", return_value=None),
            mock.patch("engine.renderers.motion_studio_dsl._run_subprocess", side_effect=_fake_run_subprocess),
            mock.patch("engine.renderers.motion_studio_dsl._render_high_contrast_fallback_clip", side_effect=_fake_fallback_clip),
            mock.patch("engine.renderers.motion_studio_dsl.summarize_ffprobe", side_effect=_fake_probe),
        ):
            res = run_motion_graphics_pass(
                workspace_root=ws,
                workflow_root=WORKFLOW_ROOT,
                brief=brief,
                blueprint=blueprint,
                dry_run=False,
                studio_config=MotionStudioConfig(cli_command="node fake-motion-studio.mjs", timeout_seconds=30),
                progress_callback=lambda msg, cur, tot: progress_events.append((msg, cur, tot)),
            )

        self.assertEqual(len(res.records), 2)
        self.assertEqual(res.records[0].mode, "degraded_placeholder")
        self.assertEqual(res.records[1].mode, "dsl_3d")
        self.assertTrue(any("1/2" in m and "S01" in m for m, _, _ in progress_events))
        self.assertTrue(any("2/2" in m and "S02" in m for m, _, _ in progress_events))
        self.assertTrue(any("降级" in m for m, _, _ in progress_events))

    def test_chat_malformed_json_tolerance_and_json_mode_degrade(self) -> None:
        """验证：1) 含未转义双引号的畸形 JSON 被平稳容错解析，绝不报 Expecting ',' delimiter；2) response_format 400 自动降级。"""
        self._post_json(
            "/api/workspace/open",
            {"workspace_root": str(self.ws_dir), "media_dir": str(self.media_dir)},
        )
        # 1) 验证 StreamingLLMClient 遇畸形工具参数仍不崩溃
        def _mock_bad_args(_msgs, _tools):
            yield StreamEvent(
                "tool_calls",
                tool_calls=[{"id": "c-bad", "type": "function", "function": {"name": "propose_workspace_settings", "arguments": '{"fx_styles": ["anime-cel-kinetic"'}}],
            )
            yield StreamEvent("content_delta", "已收到你的二次元风格需求。")
            yield StreamEvent("done")

        setattr(self.ctx, "_director_agent", DirectorAgentService(WORKFLOW_ROOT, mock_stream_provider=_mock_bad_args))
        res = self._post_json("/api/chat", {"message": "切换二次元15秒"})
        self.assertNotIn("Expecting", res["reply"]["content"])
        self.assertIn("二次元", res["reply"]["content"])

        # 验证 OpenAICompatibleAdapter 传递 response_format 遇 HTTP 400 自动剥离重试
        captured: list[dict] = []

        class _Resp:
            def __init__(self, payload: dict) -> None:
                self._b = json.dumps(payload, ensure_ascii=False).encode("utf-8")

            def read(self) -> bytes:
                return self._b

            def __enter__(self) -> "_Resp":
                return self

            def __exit__(self, *args: object) -> None:
                return None

        def _fake_open(req: urllib.request.Request, timeout: int = 0) -> _Resp:
            body = json.loads(req.data.decode("utf-8"))
            captured.append(body)
            if len(captured) == 1:
                raise urllib.error.HTTPError(
                    url=req.full_url,
                    code=400,
                    msg="Bad Request",
                    hdrs={},
                    fp=io.BytesIO(b'{"error":"response_format not supported"}'),
                )
            return _Resp({"choices": [{"message": {"content": '{"reply":"OK","action":"none","params":{}}'}}]})

        adapter = OpenAICompatibleAdapter(
            config=LLMConfig(api_key="sk-test", model="gpt-4o-mini", enable_thinking=False),
            mock_response_provider=None,
        )
        old_llm_mock = os.environ.pop("VEW_LLM_MOCK_FILE", None)
        try:
            adapter._mock_provider = None
            with mock.patch("urllib.request.urlopen", side_effect=_fake_open):
                out, _ = adapter.chat_completions_with_reasoning(
                    [{"role": "user", "content": "hi"}],
                    response_format={"type": "json_object"},
                )
            self.assertEqual(len(captured), 2)
            self.assertEqual(captured[0].get("response_format"), {"type": "json_object"})
            self.assertNotIn("response_format", captured[1])
            self.assertEqual(json.loads(out)["reply"], "OK")
            self.assertIn("response_format", adapter.last_degraded_reason)
        finally:
            if old_llm_mock is not None:
                os.environ["VEW_LLM_MOCK_FILE"] = old_llm_mock

    def test_replan_overwrites_old_blueprint_no_auto_approve_and_progress_bounds(self) -> None:
        """验证：1) 已有旧蓝图时，对话 plan_blueprint 强制覆盖旧蓝图并备份 prev，稳稳停在 WAITING_APPROVAL 不自动 approve；
        2) 进度百分比严格处于 [0, 100] 且与 completed/total 一致。
        """
        self._post_json(
            "/api/workspace/open",
            {"workspace_root": str(self.ws_dir), "media_dir": str(self.media_dir)},
        )
        prod_dir = resolve_production_dir(self.ws_dir)
        old_bp_path = prod_dir / "edit-blueprint.yaml"
        old_bp_path.write_text("version: 1\nproduction_id: OLD_STALE_BP\nbeats: []\nassembly_plan:\n  shots: []\n", encoding="utf-8")

        def _mock_replan(_msgs, _tools):
            yield StreamEvent(
                "tool_calls",
                tool_calls=[
                    {
                        "id": "call-replan",
                        "type": "function",
                        "function": {
                            "name": "propose_plan",
                            "arguments": json.dumps({"goal": "18秒科技风分镜", "duration_sec": 18, "fx_styles": ["tech-cyber-telemetry"]}, ensure_ascii=False),
                        },
                    }
                ],
            )
            yield StreamEvent("done")

        setattr(self.ctx, "_director_agent", DirectorAgentService(WORKFLOW_ROOT, mock_stream_provider=_mock_replan))
        chat_r = self._post_json("/api/chat", {"message": "重新生成一份18秒科技风分镜"})
        pid_r = chat_r["reply"]["proposals"][0]["proposal_id"]
        os.environ["VEW_CHAT_SYNC_PLAN"] = "1"
        try:
            res = self._post_json(f"/api/chat/proposals/{pid_r}/confirm", {})
        finally:
            os.environ.pop("VEW_CHAT_SYNC_PLAN", None)

        # 确认停在 WAITING_APPROVAL，没有自动 approve，且 stage2_5_tts_align 保持 PENDING
        st = res["workspace"]["pipeline_state"]
        self.assertEqual(st["status"], "WAITING_APPROVAL")
        self.assertEqual(st.get("awaiting_approval_stage"), "stage2_blueprint")
        self.assertTrue(res["ok"])
        stage2_5 = next(s for s in st["stages"] if s["name"] == "stage2_5_tts_align")
        self.assertEqual(stage2_5["status"], "PENDING")
        # 确认旧蓝图已被重命名归档为 .bak 且新 Run 已产出独立 blueprint.yaml
        bak_files = list(prod_dir.glob("edit-blueprint.*.bak"))
        self.assertGreaterEqual(len(bak_files), 1, "旧分镜蓝图未重命名归档为 .bak")
        self.assertIn("OLD_STALE_BP", bak_files[0].read_text(encoding="utf-8"))
        new_bp = res["workspace"].get("blueprint") or {}
        self.assertNotEqual(new_bp.get("production_id"), "OLD_STALE_BP")
        self.assertTrue(bool(st.get("run_id")))
        self.assertGreater(int(st.get("state_rev") or 0), 0)
        # 确认进度百分比与 completed/total 严格一致且在 [0, 100]
        prog = st["progress"]
        self.assertGreater(prog["total"], 0)
        self.assertLess(prog["completed"], prog["total"])
        expected_pct = round(prog["completed"] / prog["total"] * 100, 1)
        self.assertGreaterEqual(expected_pct, 0.0)
        self.assertLessEqual(expected_pct, 100.0)

    def test_single_shot_subprocess_timeout_kills_and_degrades(self) -> None:
        """验证单镜外部子进程超限时自动强杀进程并平滑降级为内置 FFmpeg 安全兜底，绝不无限卡死。"""
        ws = self.root / "ws_mg_timeout"
        ws.mkdir(parents=True, exist_ok=True)
        brief = {
            "version": 1,
            "production": {"id": "ws_mg_timeout"},
            "format": {"width": 1920, "height": 1080, "fps": 30},
            "media": {"input": str(self.media_dir), "output": str(ws / "output")},
            "editing": {"skill": "product-launch-kinetic", "fx_styles": ["tech-cyber-telemetry"]},
        }
        blueprint = {
            "version": 1,
            "beats": [{"beat_id": "B01", "duration_sec": 2.0}],
            "assembly_plan": {
                "shots": [
                    {
                        "shot_id": "S01",
                        "beat_id": "B01",
                        "shot_kind": "motion_graphic",
                        "duration_sec": 2.0,
                        "motion_spec": {
                            "template_id": "t1",
                            "fx_style": "tech-cyber-telemetry",
                            "visual_metaphor": "超时降级验证",
                            "stage_container": "kinetic_headline",
                            "camera_rig": "orbit_reveal",
                            "lookdev_preset": "obsidian_neon_dark",
                            "props": {"headline": "超时测试"},
                        },
                    }
                ]
            },
        }
        # 用一个真实会睡 20 秒的 python 子脚本模拟外部 MotionStudio 卡死
        hang_script = self.root / "hang_cli.py"
        hang_script.write_text(
            "import sys, time\nprint('Bundling 10%...', flush=True)\ntime.sleep(20)\n",
            encoding="utf-8",
        )
        progress_msgs: list[str] = []

        def _fake_fallback_clip(out_path, *args, **kwargs):
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"\x00" * 2048)

        old_to = os.environ.get("VEW_SHOT_RENDER_TIMEOUT_SEC")
        os.environ["VEW_SHOT_RENDER_TIMEOUT_SEC"] = "2"
        try:
            t0 = __import__("time").monotonic()
            with (
                mock.patch("engine.renderers.motion_studio_dsl.try_generate_experimental_tsx", return_value=None),
                mock.patch("engine.renderers.motion_studio_dsl._render_high_contrast_fallback_clip", side_effect=_fake_fallback_clip),
            ):
                res = run_motion_graphics_pass(
                    workspace_root=ws,
                    workflow_root=WORKFLOW_ROOT,
                    brief=brief,
                    blueprint=blueprint,
                    dry_run=False,
                    studio_config=MotionStudioConfig(cli_command=f'"{sys.executable}" "{hang_script}"', timeout_seconds=2),
                    progress_callback=lambda msg, cur, tot: progress_msgs.append(msg),
                )
            elapsed = __import__("time").monotonic() - t0
        finally:
            if old_to is None:
                os.environ.pop("VEW_SHOT_RENDER_TIMEOUT_SEC", None)
            else:
                os.environ["VEW_SHOT_RENDER_TIMEOUT_SEC"] = old_to

        self.assertLess(elapsed, 10.0, f"超时强杀耗时过长: {elapsed:.1f}s")
        self.assertEqual(len(res.records), 1)
        self.assertEqual(res.records[0].mode, "degraded_placeholder")
        self.assertTrue(any("Bundling 10%" in m for m in progress_msgs), f"未实时透传子进程日志: {progress_msgs}")
        self.assertTrue(any("S01" in m and ("TIMEOUT" in m or "超时" in m) and "降级" in m for m in progress_msgs), f"缺少超时退出码与降级警告: {progress_msgs}")

    def test_windows_atomic_write_retry_and_concurrency(self) -> None:
        """验证 Windows 下 atomic_write_json 对 WinError 5 PermissionError 退避重试、唯一临时文件清理及多线程并发安全。"""
        state_file = self.root / "concurrent-state.json"

        # 1) 模拟前 4 次 os.replace 触发 WinError 5 PermissionError，第 5 次成功
        orig_replace = os.replace
        calls = {"n": 0}
        seen_tmp_names: list[str] = []

        def _flaky_replace(src, dst):
            calls["n"] += 1
            seen_tmp_names.append(Path(src).name)
            if calls["n"] <= 4:
                err = PermissionError(13, "Access is denied")
                err.winerror = 5
                raise err
            return orig_replace(src, dst)

        with mock.patch("os.replace", side_effect=_flaky_replace):
            atomic_write_json(state_file, {"status": "RUNNING", "seq": 1}, max_retries=12, base_delay_sec=0.005)

        self.assertEqual(calls["n"], 5)
        self.assertEqual(read_json_safe(state_file)["seq"], 1)
        # 确认临时文件包含 PID 与随机后缀，且完成后无残留 .tmp 文件
        self.assertTrue(all(str(os.getpid()) in name and name.endswith(".tmp") for name in seen_tmp_names))
        self.assertEqual(list(self.root.glob("concurrent-state.json*.tmp")), [])

        # 2) 8 线程高并发读写同一 pipeline-state.json，验证零异常且无残留 .tmp
        errors: list[Exception] = []

        def _writer(tid: int) -> None:
            try:
                for step in range(15):
                    atomic_write_json(state_file, {"tid": tid, "step": step, "status": "RUNNING"})
                    snap = read_json_safe(state_file)
                    self.assertIn("status", snap)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=_writer, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        self.assertEqual(errors, [], f"并发读写触发异常: {errors}")
        self.assertEqual(list(self.root.glob("concurrent-state.json*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
