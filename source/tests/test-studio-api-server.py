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

from engine.llm_adapter import LLMConfig, OpenAICompatibleAdapter  # noqa: E402
from engine.server import create_studio_server  # noqa: E402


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

        # 4. /api/chat 真实 LLM 意图路由：plan_blueprint -> modify_blueprint
        self.chat_mock_file.write_text(
            json.dumps(
                {
                    "reply": "收到！已为你切换二次元高能风格并设定 20 秒节奏，正在规划分镜。",
                    "action": "plan_blueprint",
                    "params": {
                        "duration_sec": 20,
                        "fx_styles": ["anime-cel-kinetic"],
                        "goal": "用二次元风格做一个20秒视频",
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.environ["VEW_CHAT_MOCK_FILE"] = str(self.chat_mock_file)
        chat1 = self._post_json("/api/chat", {"message": "用二次元风格做一个20秒视频"})
        self.assertEqual(chat1["reply"]["action"], "blueprint_ready")
        self.assertIn("AI 风格选型推理", chat1["reply"]["content"])
        self.assertIsNotNone(chat1["reply"].get("blueprint_card"))
        self.assertEqual(chat1["workspace"]["pipeline_state"]["status"], "WAITING_APPROVAL")
        self.assertEqual(chat1["workspace"]["brief"]["editing"]["fx_styles"], ["anime-cel-kinetic"])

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

        # 测试 modify_blueprint 意图修改第 1 镜
        self.chat_mock_file.write_text(
            json.dumps(
                {
                    "reply": "已为你将第 1 镜调整为 2 秒并切换为二次元高能风格。",
                    "action": "modify_blueprint",
                    "params": {
                        "shot_edits": [{"shot_index": 1, "duration_sec": 2.0, "fx_style": "anime-cel-kinetic"}]
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        chat2 = self._post_json("/api/chat", {"message": "把第 1 镜换成二次元动漫风，缩短到 2 秒"})
        self.assertEqual(chat2["reply"]["action"], "blueprint_edited")
        edited_shot = chat2["reply"]["blueprint_card"]["assembly_plan"]["shots"][0]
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

            # 3) 通过真实 /api/chat 端到端走通真实适配器并返回 reasoning_text
            self._post_json(
                "/api/workspace/open",
                {"workspace_root": str(self.ws_dir), "media_dir": str(self.media_dir)},
            )
            os.environ["VEW_LLM_API_KEY"] = "sk-real-test"
            call_idx["n"] = 1  # 本次直接返回成功响应（含 <think>）
            orig_urlopen = urllib.request.urlopen

            def _selective_urlopen(req_or_url, *args, **kwargs):
                url_str = req_or_url.full_url if isinstance(req_or_url, urllib.request.Request) else str(req_or_url)
                if "/chat/completions" in url_str:
                    return _fake_urlopen_degrade(req_or_url, timeout=kwargs.get("timeout", 60))
                return orig_urlopen(req_or_url, *args, **kwargs)

            with mock.patch("urllib.request.urlopen", side_effect=_selective_urlopen):
                chat_res = self._post_json("/api/chat", {"message": "帮我把风格设为二次元20秒"})
            self.assertEqual(chat_res["reply"]["action"], "settings_updated")
            self.assertIn("先分析用户素材与风格诉求", chat_res["reply"].get("reasoning_text", ""))
            self.assertEqual(chat_res["workspace"]["brief"]["editing"]["fx_styles"], ["anime-cel-kinetic"])
        finally:
            if old_llm_mock is not None:
                os.environ["VEW_LLM_MOCK_FILE"] = old_llm_mock
            if old_chat_mock is not None:
                os.environ["VEW_CHAT_MOCK_FILE"] = old_chat_mock
            if old_key is None:
                os.environ.pop("VEW_LLM_API_KEY", None)
            else:
                os.environ["VEW_LLM_API_KEY"] = old_key


if __name__ == "__main__":
    unittest.main()
