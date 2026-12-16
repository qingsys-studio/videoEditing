#!/usr/bin/env python3
"""Stage 2 定点 LLM 认知适配器与分镜蓝图规划器离线单元测试。

覆盖场景：
1. cli.py init 扩展参数（--goal / --script / --duration / --aspect）写入 brief.yaml 与异常拦截。
2. llm_adapter 配置优先级（环境变量 > 工作区配置 > 默认值）与 VEW_LLM_MOCK_FILE 离线加载。
3. 正常生成符合 edit-blueprint.yaml 契约的蓝图（含 footage 与 motion_graphic+motion_spec）。
4. 模拟模型首次输出引用不存在的素材文件名，校验器拦截并触发自愈重试修正。
5. 连续超限失败时准确触发 Fail Closed 并持久化错误堆栈至 pipeline-state.json。
"""

from __future__ import annotations

from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

import yaml

TESTS_DIR = Path(__file__).resolve().parent
SOURCE_ROOT = TESTS_DIR.parent
WORKFLOW_ROOT = SOURCE_ROOT / "payload" / "video-workflow"
CLI_PATH = WORKFLOW_ROOT / "cli.py"

if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.blueprint_planner import (  # noqa: E402
    assemble_planner_context,
    validate_edit_blueprint,
)
from engine.llm_adapter import load_llm_config  # noqa: E402
from engine.state_machine import (  # noqa: E402
    STAGE_COMPLETED,
    STAGE_FAILED,
    STAGE_PENDING,
    STATUS_FAILED,
    STATUS_WAITING_APPROVAL,
    PipelineStateMachine,
)


def _valid_blueprint_yaml(production_id: str, footage_asset: str = "street_walk.mp4") -> str:
    doc = {
        "version": 1,
        "production_id": production_id,
        "style": {"skill": "observational-info-short"},
        "author_intent": {"global": "展示维也纳周日闭店的生活观察", "local": []},
        "review_before_edit": False,
        "beats": [
            {
                "beat_id": "B01",
                "narrative_function": "ESTABLISH",
                "source_content_range": "0.0-4.0",
                "audience_effect": "curiosity",
                "visual_intent": "街道建置镜头，展示周日安静氛围",
                "pacing": "medium",
                "sound_music_intent": "narration dominant",
                "subtitle_graphics_intent": "standard caption",
                "capability_requirements": {
                    "required": ["visual.select_asset", "visual.reframe.static", "edit.cut"],
                    "preferred": ["visual.motion.push_in"],
                    "optional": [],
                },
            },
            {
                "beat_id": "B02",
                "narrative_function": "EVIDENCE",
                "source_content_range": "4.0-8.5",
                "audience_effect": "clarity",
                "visual_intent": "动态信息卡呈现闭店时间规则，再切回街景特写",
                "pacing": "medium-fast",
                "sound_music_intent": "narration dominant",
                "subtitle_graphics_intent": "keyword emphasis on Sunday",
                "capability_requirements": {
                    "required": ["edit.cut"],
                    "preferred": ["visual.reframe.static"],
                    "optional": ["graphics.text.motion"],
                },
            },
        ],
        "capability_requirements": {
            "required": ["visual.select_asset", "visual.reframe.static", "edit.cut"],
            "preferred": ["edit.transition.cross_dissolve"],
            "optional": [],
        },
        "assembly_plan": {
            "shots": [
                {
                    "shot_id": "B01-S01",
                    "beat_id": "B01",
                    "shot_kind": "footage",
                    "source_asset": footage_asset,
                    "source_range": {"in_sec": 0.0, "out_sec": 4.0},
                    "timeline_duration_sec": 4.0,
                    "reframe": {"required": True, "applied": False, "scale": None, "position": {"x": 0, "y": 0}},
                    "pacing_exempt": False,
                    "editorial_reason": None,
                },
                {
                    "shot_id": "B02-S01",
                    "beat_id": "B02",
                    "shot_kind": "motion_graphic",
                    "source_asset": None,
                    "timeline_duration_sec": 2.5,
                    "motion_spec": {
                        "template_id": "fact_callout_card_v1",
                        "props": {"headline": "周日全天闭店", "subtext": "法定营业时间限制"},
                    },
                    "pacing_exempt": False,
                    "editorial_reason": "结构化事实卡片",
                },
                {
                    "shot_id": "B02-S02",
                    "beat_id": "B02",
                    "shot_kind": "footage",
                    "source_asset": "shop_door.mp4",
                    "source_range": {"in_sec": 1.0, "out_sec": 3.0},
                    "timeline_duration_sec": 2.0,
                    "reframe": {"required": True, "applied": False, "scale": None, "position": {"x": 0, "y": 0}},
                    "pacing_exempt": False,
                    "editorial_reason": None,
                },
            ]
        },
        "notes": "Offline mock blueprint",
    }
    return "```yaml\n" + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False) + "```"


def _run_cli(args: list[str], env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )


class TestBlueprintPlanner(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vew-bp-planner-")
        self.root = Path(self._tmp.name)
        self.media_dir = self.root / "media-input"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        (self.media_dir / "street_walk.mp4").write_bytes(b"fake-video-1")
        (self.media_dir / "shop_door.mp4").write_bytes(b"fake-video-2")
        (self.media_dir / "narration.wav").write_bytes(b"fake-audio-1")
        self.script_file = self.root / "voice_script.txt"
        self.script_file.write_text("在维也纳，周日几乎所有超市和商店都会关门。", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_cli_init_extended_args_and_llm_config_priority(self) -> None:
        """验证 cli.py init 的 --goal/--script/--duration/--aspect 与 llm_config 优先级。"""
        ws = self.root / "N10-init-ext"
        proc = _run_cli(
            [
                "init",
                "--workspace",
                str(ws),
                "--style",
                "observational-info-short",
                "--media",
                str(self.media_dir),
                "--goal",
                "展示维也纳周日闭店的生活观察",
                "--script",
                str(self.script_file),
                "--duration",
                "45",
                "--aspect",
                "16:9",
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

        brief = yaml.safe_load((ws / "video-workflow" / "production" / "brief.yaml").read_text(encoding="utf-8"))
        self.assertEqual(brief["production"]["description"], "展示维也纳周日闭店的生活观察")
        self.assertEqual(brief["content"]["author_intent"]["global"], "展示维也纳周日闭店的生活观察")
        self.assertEqual(brief["assets"]["script"]["path"], str(self.script_file.resolve()))
        self.assertTrue(brief["assets"]["script"]["frozen"])
        self.assertEqual(brief["content"]["authority"]["type"], "script")
        self.assertEqual(brief["format"]["orientation"], "horizontal")
        self.assertEqual(brief["format"]["width"], 1920)
        self.assertEqual(brief["format"]["height"], 1080)
        self.assertEqual(brief["format"]["target_duration_seconds"]["target"], 45.0)

        # 不存在的 --script 必须 Fail Closed
        proc_bad = _run_cli(
            [
                "init",
                "--workspace",
                str(self.root / "N10-bad-script"),
                "--style",
                "observational-info-short",
                "--media",
                str(self.media_dir),
                "--script",
                str(self.root / "missing.txt"),
            ]
        )
        self.assertNotEqual(proc_bad.returncode, 0)

        # 验证 llm-config 优先级：env > workspace runtime/llm-config.yaml
        ws_runtime = ws / "video-workflow" / "runtime"
        ws_runtime.mkdir(parents=True, exist_ok=True)
        (ws_runtime / "llm-config.yaml").write_text(
            "base_url: https://ws.example/v1\nmodel: ws-model\napi_key: ws-key\n",
            encoding="utf-8",
        )
        cfg_ws = load_llm_config(workspace_root=ws, workflow_root=WORKFLOW_ROOT, env={})
        self.assertEqual(cfg_ws.model, "ws-model")
        self.assertEqual(cfg_ws.api_key, "ws-key")

        cfg_env = load_llm_config(
            workspace_root=ws,
            workflow_root=WORKFLOW_ROOT,
            env={"VEW_LLM_MODEL": "env-model", "VEW_LLM_API_KEY": "env-key"},
        )
        self.assertEqual(cfg_env.model, "env-model")
        self.assertEqual(cfg_env.api_key, "env-key")
        self.assertEqual(cfg_env.base_url, "https://ws.example/v1")

    def test_02_normal_blueprint_generation_via_mock_file(self) -> None:
        """通过 VEW_LLM_MOCK_FILE 离线运行 CLI，正常生成并通过强校验落盘 edit-blueprint.yaml。"""
        ws = self.root / "N11-normal-bp"
        proc_init = _run_cli(
            [
                "init",
                "--workspace",
                str(ws),
                "--style",
                "observational-info-short",
                "--media",
                str(self.media_dir),
                "--goal",
                "维也纳周日观察",
                "--script",
                str(self.script_file),
                "--duration",
                "30",
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        mock_file = self.root / "mock-ok.json"
        mock_file.write_text(
            json.dumps([_valid_blueprint_yaml("N11-normal-bp")], ensure_ascii=False),
            encoding="utf-8",
        )

        # 正常模式（不传 --dry-run），在 stage2_blueprint 后挂起
        proc_run = _run_cli(
            ["run", "--workspace", str(ws), "--pause-after", "stage2_blueprint", "--json"],
            env_extra={"VEW_LLM_MOCK_FILE": str(mock_file)},
        )
        self.assertEqual(proc_run.returncode, 0, proc_run.stderr)
        status_obj = json.loads(proc_run.stdout)
        self.assertEqual(status_obj["status"], STATUS_WAITING_APPROVAL)
        self.assertEqual(status_obj["current_stage"], "stage2_blueprint")

        # 校验 edit-blueprint.yaml 已落盘且通过强校验
        bp_path = ws / "video-workflow" / "production" / "edit-blueprint.yaml"
        self.assertTrue(bp_path.is_file())
        bp = yaml.safe_load(bp_path.read_text(encoding="utf-8"))
        ctx_bundle = assemble_planner_context(ws, WORKFLOW_ROOT)
        self.assertEqual(validate_edit_blueprint(bp, ctx_bundle["brief"], ctx_bundle["media_audit"]), [])

        # 检查状态文件记录了 model 与 retries=0
        raw_state = json.loads(
            (ws / "video-workflow" / "production" / "pipeline-state.json").read_text(encoding="utf-8")
        )
        st2 = raw_state["stages"]["stage2_blueprint"]
        self.assertEqual(st2["status"], STAGE_COMPLETED)
        self.assertEqual(st2["details"]["mode"], "llm_planner")
        self.assertEqual(st2["details"]["retries"], 0)
        self.assertEqual(st2["details"]["attempts"], 1)
        self.assertTrue(st2["details"]["used_mock"])

    def test_03_hallucinated_asset_triggers_retry_and_self_heal(self) -> None:
        """模拟模型首次引用不存在素材名，校验器拦截并追问修正后通过。"""
        ws = self.root / "N12-retry-heal"
        proc_init = _run_cli(
            [
                "init",
                "--workspace",
                str(ws),
                "--style",
                "observational-info-short",
                "--media",
                str(self.media_dir),
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        received_prompts: list[list[dict[str, str]]] = []

        def mock_provider(messages: list[dict[str, str]], attempt: int) -> str:
            received_prompts.append(list(messages))
            if attempt == 0:
                # 首次故意编造不存在的素材名
                return _valid_blueprint_yaml("N12-retry-heal", footage_asset="hallucinated_cafe.mp4")
            # 第 2 次收到报错反馈后修正为真实素材名
            return _valid_blueprint_yaml("N12-retry-heal", footage_asset="street_walk.mp4")

        sm = PipelineStateMachine(workspace_root=ws, workflow_root=WORKFLOW_ROOT)
        state = sm.run(
            pause_after="stage2_blueprint",
            dry_run=False,
            options={"mock_response_provider": mock_provider, "max_retries": 2},
        )
        self.assertEqual(state["status"], STATUS_WAITING_APPROVAL)
        st2 = state["stages"]["stage2_blueprint"]
        self.assertEqual(st2["status"], STAGE_COMPLETED)
        self.assertEqual(st2["details"]["attempts"], 2)
        self.assertEqual(st2["details"]["retries"], 1)

        # 验证第 2 次调用的追问消息中包含被拦截的幻觉文件名
        self.assertEqual(len(received_prompts), 2)
        feedback_msg = received_prompts[1][-1]["content"]
        self.assertIn("hallucinated_cafe.mp4", feedback_msg)

    def test_04_exhausted_retries_trigger_fail_closed(self) -> None:
        """模拟模型连续超限输出非法蓝图，准确触发 Fail Closed 并持久化错误到 pipeline-state.json。"""
        ws = self.root / "N13-fail-closed"
        proc_init = _run_cli(
            [
                "init",
                "--workspace",
                str(ws),
                "--style",
                "observational-info-short",
                "--media",
                str(self.media_dir),
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        call_count = {"n": 0}

        def always_bad_provider(_messages: list[dict[str, str]], _attempt: int) -> str:
            call_count["n"] += 1
            # 持续编造不存在的素材名
            return _valid_blueprint_yaml("N13-fail-closed", footage_asset="nonexistent_999.mp4")

        sm = PipelineStateMachine(workspace_root=ws, workflow_root=WORKFLOW_ROOT)
        state = sm.run(
            pause_after="stage2_blueprint",
            dry_run=False,
            options={"mock_response_provider": always_bad_provider, "max_retries": 2},
        )
        # 首次 + 2 次重试 = 共 3 次调用后触发 Fail Closed
        self.assertEqual(call_count["n"], 3)
        self.assertEqual(state["status"], STATUS_FAILED)
        self.assertEqual(state["current_stage"], "stage2_blueprint")
        self.assertEqual(state["stages"]["stage2_blueprint"]["status"], STAGE_FAILED)
        self.assertEqual(state["stages"]["stage3_capability_resolution"]["status"], STAGE_PENDING)
        self.assertIsNotNone(state["last_error"])
        self.assertEqual(state["last_error"]["error_type"], "LLMValidationExhaustedError")
        self.assertIn("nonexistent_999.mp4", state["last_error"]["message"])
        # 确认未写出非法 edit-blueprint.yaml
        self.assertFalse((ws / "video-workflow" / "production" / "edit-blueprint.yaml").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
