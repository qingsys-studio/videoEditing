#!/usr/bin/env python3
"""Phase 2 Step 2.1 单元测试：product-launch-kinetic 风格包与 Stage 4.5 增量动画渲染管线。

验证：
1. product-launch-kinetic 风格包可被独立注册表加载且 01~08 契约完整。
2. blueprint_planner 自动聚合 04-typography-graphics.md 与 05-sound-music.md，
   并强校验 motion_spec 的 visual_metaphor / stage_container / camera_rig / lookdev_preset / props（缺失触发重试自愈）。
3. Stage 4.5 的 SHA256 增量缓存命中、修改关联截图触发单镜失效重渲、Mock 外部 MotionStudio CLI 调用
   与 sfx-cues.json 音效事件自动汇总。
4. Fallback 模式下完整 cli.py run 端到端出片并通过 FINAL_ARTIFACT_GATE。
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

from engine.blueprint_planner import assemble_planner_context, build_planner_messages  # noqa: E402
from engine.ffmpeg_assembler import summarize_ffprobe  # noqa: E402
from engine.motion_graphics_runner import MotionStudioConfig, run_motion_graphics_pass  # noqa: E402
from engine.state_machine import STATUS_COMPLETED, STATUS_WAITING_APPROVAL, PipelineStateMachine  # noqa: E402
from engine.style_registry import resolve_style  # noqa: E402


def _run(cmd: list[str], env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )


def _create_test_media(media_dir: Path) -> None:
    media_dir.mkdir(parents=True, exist_ok=True)
    # 1. 产品截图 PNG（作为 motion_spec.props.screenshot_asset 关联文件，用于验证截图变更触发缓存失效）
    r_img = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:duration=0.1",
            "-frames:v",
            "1",
            str(media_dir / "dashboard_ui.png"),
        ]
    )
    if r_img.returncode != 0:
        raise RuntimeError(f"生成测试截图失败: {r_img.stderr}")

    # 2. 实拍产品演示短片
    r_vid = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=30:duration=3.0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(media_dir / "demo_capture.mp4"),
        ]
    )
    if r_vid.returncode != 0:
        raise RuntimeError(f"生成测试视频失败: {r_vid.stderr}")

    # 3. 宣发旁白音轨
    r_aud = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:sample_rate=48000:duration=7.0",
            "-af",
            "volume=-20dB,aformat=channel_layouts=stereo",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(media_dir / "launch_voice.wav"),
        ]
    )
    if r_aud.returncode != 0:
        raise RuntimeError(f"生成测试旁白失败: {r_aud.stderr}")


def _build_launch_blueprint_dict(production_id: str, omit_metaphor: bool = False) -> dict:
    hook_spec = {
        "template_id": "kinetic_hook_particle_v1",
        "visual_metaphor": "杂乱窗口碎片磁吸坍缩为一条发光指令栏",
        "stage_container": "particle_metaphor",
        "camera_rig": "spring_dolly_in",
        "lookdev_preset": "obsidian_neon_dark",
        "props": {"headline": "告别繁琐剪辑", "accent_color": "#38BDF8"},
        "sfx_cues": [{"type": "bass_drop", "offset_sec": 0.1, "volume": 0.85}],
    }
    if omit_metaphor:
        del hook_spec["visual_metaphor"]
        del hook_spec["camera_rig"]

    return {
        "version": 1,
        "production_id": production_id,
        "style": {"skill": "product-launch-kinetic"},
        "author_intent": {"global": "发布新一代自动化视频剪辑引擎", "local": []},
        "review_before_edit": False,
        "beats": [
            {
                "beat_id": "B01",
                "narrative_function": "01_hook",
                "source_content_range": "0.0-2.0",
                "audience_effect": "intrigue",
                "visual_intent": "杂乱窗口碎片磁吸坍缩为一条发光指令栏",
                "pacing": "fast",
                "sound_music_intent": "bass_drop impact",
            },
            {
                "beat_id": "B02",
                "narrative_function": "02_reveal",
                "source_content_range": "2.0-4.0",
                "audience_effect": "awe",
                "visual_intent": "3D 玻璃浏览器舞台环绕亮相产品主界面",
                "pacing": "medium",
                "sound_music_intent": "whoosh into ui_click",
            },
            {
                "beat_id": "B03",
                "narrative_function": "03_feature_choreography",
                "source_content_range": "4.0-6.0",
                "audience_effect": "clarity",
                "visual_intent": "微距实拍演示与推镜收尾",
                "pacing": "medium-fast",
                "sound_music_intent": "narration dominant",
            },
        ],
        "capability_requirements": {
            "required": ["visual.select_asset", "visual.reframe.static", "edit.cut"],
            "preferred": ["graphics.motion.render_clip", "graphics.ui_showcase.animate", "audio.sfx.place"],
            "optional": [],
        },
        "assembly_plan": {
            "shots": [
                {
                    "shot_id": "B01-S01",
                    "beat_id": "B01",
                    "shot_kind": "motion_graphic",
                    "source_asset": None,
                    "timeline_duration_sec": 2.0,
                    "motion_spec": hook_spec,
                },
                {
                    "shot_id": "B02-S01",
                    "beat_id": "B02",
                    "shot_kind": "motion_graphic",
                    "source_asset": None,
                    "timeline_duration_sec": 2.0,
                    "motion_spec": {
                        "template_id": "stage_reveal_glass_v1",
                        "visual_metaphor": "悬浮玻璃控制台在暗场光晕中旋转定格",
                        "stage_container": "glass_browser_3d",
                        "camera_rig": "orbit_reveal",
                        "lookdev_preset": "obsidian_neon_dark",
                        "props": {
                            "headline": "一键生成成片",
                            "screenshot_asset": "dashboard_ui.png",
                        },
                        "sfx_cues": [
                            {"type": "whoosh", "offset_sec": 0.0, "volume": 0.7},
                            {"type": "ui_click", "offset_sec": 1.1, "volume": 0.8},
                        ],
                    },
                },
                {
                    "shot_id": "B03-S01",
                    "beat_id": "B03",
                    "shot_kind": "footage",
                    "source_asset": "demo_capture.mp4",
                    "source_range": {"in_sec": 0.0, "out_sec": 2.0},
                    "timeline_duration_sec": 2.0,
                    "motion": "push_in",
                },
            ]
        },
        "notes": "Product launch kinetic test blueprint",
    }


def _write_mock_motion_studio_cli(script_path: Path, counter_file: Path) -> None:
    """创建一个离线 Mock 外部 MotionStudio CLI 脚本：记录调用次数并用 ffmpeg 输出真实 MP4 + SFX JSON。"""
    code = f"""
import argparse, json, subprocess
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--spec", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--sfx-out", required=True)
args = ap.parse_args()

spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
counter = Path({str(counter_file)!r})
calls = json.loads(counter.read_text(encoding="utf-8")) if counter.is_file() else []
calls.append(spec["shot_id"])
counter.write_text(json.dumps(calls), encoding="utf-8")

w, h, fps, dur = spec["width"], spec["height"], spec["fps"], spec["duration_sec"]
subprocess.run([
    "ffmpeg", "-y", "-hide_banner", "-f", "lavfi",
    "-i", f"color=c=#1E293B:s={{w}}x{{h}}:r={{fps}}:d={{dur}}",
    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an", args.out
], check=True, capture_output=True)

Path(args.sfx_out).write_text(json.dumps({{
    "cues": [{{"type": "whoosh", "offset_sec": 0.25, "volume": 0.65}}]
}}), encoding="utf-8")
"""
    script_path.write_text(code.strip() + "\n", encoding="utf-8")


class TestProductLaunchMotionPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vew-launch-mg-")
        self.root = Path(self._tmp.name)
        self.media_dir = self.root / "media-input"
        _create_test_media(self.media_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_style_contract_and_planner_validation_self_heal(self) -> None:
        """验证 product-launch-kinetic 注册表加载、04/05 上下文注入与 motion_spec 缺失自愈。"""
        desc = resolve_style("product-launch-kinetic", workflow_root=WORKFLOW_ROOT)
        self.assertEqual(desc.display_name, "产品宣发 · 动力学视觉")
        self.assertEqual(desc.source_kind, "standalone_styles")
        self.assertEqual(desc.profile["taste_axes"]["metaphor_over_literal"], "strong")
        self.assertEqual(desc.profile["taste_axes"]["kinetic_over_static"], "strong")

        ws = self.root / "PL01-planner"
        proc_init = _run(
            [
                sys.executable,
                str(CLI_PATH),
                "init",
                "--workspace",
                str(ws),
                "--style",
                "product-launch-kinetic",
                "--media",
                str(self.media_dir),
                "--backend",
                "ffmpeg",
                "--goal",
                "发布新一代自动化视频剪辑引擎",
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        prompts_seen: list[list[dict[str, str]]] = []

        def mock_provider(messages: list[dict[str, str]], attempt: int) -> str:
            prompts_seen.append(list(messages))
            if attempt == 0:
                return yaml.safe_dump(
                    _build_launch_blueprint_dict("PL01-planner", omit_metaphor=True),
                    allow_unicode=True,
                    sort_keys=False,
                )
            return yaml.safe_dump(
                _build_launch_blueprint_dict("PL01-planner", omit_metaphor=False),
                allow_unicode=True,
                sort_keys=False,
            )

        sm = PipelineStateMachine(workspace_root=ws, workflow_root=WORKFLOW_ROOT)
        state = sm.run(
            pause_after="stage2_blueprint",
            dry_run=False,
            options={"mock_response_provider": mock_provider, "max_retries": 2},
        )
        self.assertEqual(state["status"], STATUS_WAITING_APPROVAL)
        self.assertEqual(state["stages"]["stage2_blueprint"]["details"]["retries"], 1)

        # 验证上下文已注入 04-typography-graphics.md 与 05-sound-music.md
        ctx_bundle = assemble_planner_context(ws, WORKFLOW_ROOT)
        self.assertIn("references/04-typography-graphics.md", ctx_bundle["style_bundle"])
        self.assertIn("references/05-sound-music.md", ctx_bundle["style_bundle"])
        msgs = build_planner_messages(ctx_bundle)
        self.assertIn("glass_browser_3d", msgs[1]["content"])
        self.assertIn("bass_drop", msgs[1]["content"])
        # 验证追问中明确指出了缺失的 visual_metaphor 与 camera_rig
        self.assertIn("visual_metaphor", prompts_seen[1][-1]["content"])
        self.assertIn("camera_rig", prompts_seen[1][-1]["content"])

    def test_02_stage4_5_incremental_cache_external_cli_and_sfx_merge(self) -> None:
        """验证 Stage 4.5 Mock 外部 CLI 调度、SHA256 缓存命中、截图变更精准失效与 sfx-cues 汇总。"""
        ws = self.root / "PL02-cache"
        proc_init = _run(
            [
                sys.executable,
                str(CLI_PATH),
                "init",
                "--workspace",
                str(ws),
                "--style",
                "product-launch-kinetic",
                "--media",
                str(self.media_dir),
                "--backend",
                "ffmpeg",
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        brief = yaml.safe_load((ws / "video-workflow" / "production" / "brief.yaml").read_text(encoding="utf-8"))
        bp = _build_launch_blueprint_dict("PL02-cache")

        mock_cli = self.root / "mock_motion_studio.py"
        counter_file = self.root / "cli_calls.json"
        _write_mock_motion_studio_cli(mock_cli, counter_file)
        studio_cfg = MotionStudioConfig(
            cli_command=f'"{sys.executable}" "{mock_cli}"',
            timeout_seconds=60,
            source="test",
        )

        # 第 1 次运行：两个 motion_graphic 镜头均应调用外部 CLI 渲染
        res1 = run_motion_graphics_pass(
            workspace_root=ws,
            workflow_root=WORKFLOW_ROOT,
            brief=brief,
            blueprint=bp,
            dry_run=False,
            studio_config=studio_cfg,
        )
        self.assertTrue(res1.external_cli_used)
        self.assertEqual(res1.rendered_count, 2)
        self.assertEqual(res1.cache_hits, 0)
        self.assertIsNotNone(res1.sfx_cues_path)
        calls_after_1 = json.loads(counter_file.read_text(encoding="utf-8"))
        self.assertEqual(calls_after_1, ["B01-S01", "B02-S01"])

        # 验证 sfx-cues.json 汇总（包含全局 start_sec 换算与自动合成的物理音频文件）
        sfx_doc = json.loads(res1.sfx_cues_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(sfx_doc["cues"]), 3)
        self.assertTrue(any(c["type"] == "bass_drop" and c["start_sec"] == 0.1 for c in sfx_doc["cues"]))
        self.assertTrue(any(c["type"] == "ui_click" and c["start_sec"] == 3.1 for c in sfx_doc["cues"]))
        self.assertTrue(all(Path(c["path"]).is_file() for c in sfx_doc["cues"]))

        # 第 2 次无改动运行：100% 命中 SHA256 缓存，不重复调用外部 CLI
        res2 = run_motion_graphics_pass(
            workspace_root=ws,
            workflow_root=WORKFLOW_ROOT,
            brief=brief,
            blueprint=bp,
            dry_run=False,
            studio_config=studio_cfg,
        )
        self.assertEqual(res2.rendered_count, 0)
        self.assertEqual(res2.cache_hits, 2)
        self.assertEqual(json.loads(counter_file.read_text(encoding="utf-8")), ["B01-S01", "B02-S01"])

        # 修改 B02-S01 关联的截图文件内容：仅 B02-S01 缓存失效重渲，B01-S01 依然命中缓存
        (self.media_dir / "dashboard_ui.png").write_bytes(
            (self.media_dir / "dashboard_ui.png").read_bytes() + b"v2-modified"
        )
        res3 = run_motion_graphics_pass(
            workspace_root=ws,
            workflow_root=WORKFLOW_ROOT,
            brief=brief,
            blueprint=bp,
            dry_run=False,
            studio_config=studio_cfg,
        )
        self.assertEqual(res3.rendered_count, 1)
        self.assertEqual(res3.cache_hits, 1)
        self.assertEqual(json.loads(counter_file.read_text(encoding="utf-8")), ["B01-S01", "B02-S01", "B02-S01"])

    def test_03_e2e_product_launch_fallback_render_and_gate_pass(self) -> None:
        """未配置外部 MotionStudio 时，完整跑通 Fallback 渲染 + SFX 混音 + FFmpeg 出片 + FINAL_ARTIFACT_GATE。"""
        ws = self.root / "PL03-e2e"
        proc_init = _run(
            [
                sys.executable,
                str(CLI_PATH),
                "init",
                "--workspace",
                str(ws),
                "--style",
                "product-launch-kinetic",
                "--media",
                str(self.media_dir),
                "--backend",
                "ffmpeg",
                "--goal",
                "产品宣发端到端自动成片",
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        mock_bp_file = self.root / "mock-launch-bp.json"
        mock_bp_file.write_text(
            json.dumps(
                [yaml.safe_dump(_build_launch_blueprint_dict("PL03-e2e"), allow_unicode=True, sort_keys=False)],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        proc_run = _run(
            [sys.executable, str(CLI_PATH), "run", "--workspace", str(ws), "--json"],
            env_extra={"VEW_LLM_MOCK_FILE": str(mock_bp_file), "VEW_MOTION_STUDIO_CLI": ""},
        )
        self.assertEqual(proc_run.returncode, 0, f"STDOUT:\n{proc_run.stdout}\nSTDERR:\n{proc_run.stderr}")
        st = json.loads(proc_run.stdout)
        self.assertEqual(st["status"], STATUS_COMPLETED)

        final_mp4 = ws / "output" / "PL03-e2e_V1.mp4"
        self.assertTrue(final_mp4.is_file())
        probe = summarize_ffprobe(final_mp4)
        self.assertEqual(probe["width"], 1080)
        self.assertEqual(probe["height"], 1920)
        self.assertAlmostEqual(probe["duration_sec"], 6.0, delta=0.35)

        gate_doc = json.loads(
            (ws / "video-workflow" / "production" / "final-artifact-gate-result.json").read_text(encoding="utf-8-sig")
        )
        self.assertEqual(gate_doc["verdict"], "PASS", json.dumps(gate_doc, ensure_ascii=False, indent=2))
        self.assertEqual(gate_doc["checks"]["BLACK_BAR_QA"], "PASS")
        self.assertEqual(gate_doc["checks"]["AUDIO_LOUDNESS_QA"], "PASS")


if __name__ == "__main__":
    unittest.main(verbosity=2)
