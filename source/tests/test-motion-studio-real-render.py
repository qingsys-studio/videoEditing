#!/usr/bin/env python3
"""Phase 2 Step 2.2 真实渲染联调测试：MotionStudio (Remotion + Three.js) × Stage 4.5 × FFmpeg。

当宿主机存在 D:\\soft\\MotionStudio\\cli.mjs 与 node_modules 时执行真实渲染；
未安装外部 MotionStudio 的干净环境自动 SKIP，确保不影响 CI/Release Gate。
"""

from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

import yaml

TESTS_DIR = Path(__file__).resolve().parent
SOURCE_ROOT = TESTS_DIR.parent
WORKFLOW_ROOT = SOURCE_ROOT / "payload" / "video-workflow"
CLI_PATH = WORKFLOW_ROOT / "cli.py"
MOTION_STUDIO_CLI = Path(r"D:\soft\MotionStudio\cli.mjs")
MOTION_STUDIO_MODULES = Path(r"D:\soft\MotionStudio\node_modules")

if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.ffmpeg_assembler import summarize_ffprobe  # noqa: E402
from engine.state_machine import STATUS_COMPLETED  # noqa: E402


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


def _generate_highres_ui_screenshot(out_png: Path) -> None:
    """用 FFmpeg 合成一张 1920x1080 高分模拟产品 UI 界面截图。"""
    vf = (
        "drawbox=x=0:y=0:w=1920:h=96:color=#1E293B:t=fill,"
        "drawbox=x=48:y=140:w=360:h=880:color=#1E293B:t=fill,"
        "drawbox=x=456:y=140:w=1416:h=410:color=#0F172A:t=fill,"
        "drawbox=x=456:y=140:w=1416:h=410:color=#38BDF8@0.6:t=4,"
        "drawbox=x=456:y=590:w=680:h=430:color=#1E293B:t=fill,"
        "drawbox=x=1192:y=590:w=680:h=430:color=#1E293B:t=fill,"
        "drawbox=x=920:y=460:w=280:h=80:color=#38BDF8:t=fill"
    )
    r = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "color=c=#0B1120:s=1920x1080:d=0.1",
            "-vf",
            vf,
            "-frames:v",
            "1",
            str(out_png),
        ]
    )
    if r.returncode != 0:
        raise RuntimeError(f"生成模拟 UI 截图失败: {r.stderr}")


def _generate_voice_wav(out_wav: Path) -> None:
    r = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=260:sample_rate=48000:duration=6.5",
            "-af",
            "volume=-20dB,aformat=channel_layouts=stereo",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
    )
    if r.returncode != 0:
        raise RuntimeError(f"生成测试旁白失败: {r.stderr}")


def _extract_frame_hash(video_path: Path, timestamp_sec: float, out_png: Path) -> str:
    r = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-ss",
            f"{timestamp_sec:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(out_png),
        ]
    )
    if r.returncode != 0 or not out_png.is_file():
        raise RuntimeError(f"抽帧失败 (t={timestamp_sec}s): {r.stderr}")
    return hashlib.sha256(out_png.read_bytes()).hexdigest()


def _build_real_launch_blueprint(production_id: str) -> str:
    doc = {
        "version": 1,
        "production_id": production_id,
        "style": {"skill": "product-launch-kinetic"},
        "author_intent": {"global": "MotionStudio 真实程序化动画三镜宣发联调", "local": []},
        "review_before_edit": False,
        "beats": [
            {
                "beat_id": "B01",
                "narrative_function": "01_hook",
                "source_content_range": "0.0-1.8",
                "audience_effect": "intrigue",
                "visual_intent": "粒子碎片磁吸坍缩为发光核心，抛出产品主张",
                "pacing": "fast",
                "sound_music_intent": "bass_drop impact",
            },
            {
                "beat_id": "B02",
                "narrative_function": "02_reveal",
                "source_content_range": "1.8-3.8",
                "audience_effect": "awe",
                "visual_intent": "3D 磨砂玻璃浏览器承载高分 UI 界面环绕亮相",
                "pacing": "medium",
                "sound_music_intent": "whoosh into reveal",
            },
            {
                "beat_id": "B03",
                "narrative_function": "03_feature_choreography",
                "source_content_range": "3.8-5.8",
                "audience_effect": "clarity",
                "visual_intent": "微距光标弹簧飞入点击高亮按钮并弹出 2.2x 景深放大镜",
                "pacing": "medium-fast",
                "sound_music_intent": "ui_click tactile snap",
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
                    "timeline_duration_sec": 1.8,
                    "motion_spec": {
                        "template_id": "kinetic_hook_particle_v1",
                        "visual_metaphor": "杂乱窗口碎片磁吸坍缩为发光核心",
                        "stage_container": "particle_metaphor",
                        "camera_rig": "spring_dolly_in",
                        "lookdev_preset": "obsidian_neon_dark",
                        "props": {
                            "headline": "重塑自动化视频剪辑",
                            "subtext": "粒子级物理运镜 · 零幻灯片感",
                            "accent_color": "#38BDF8",
                        },
                        "sfx_cues": [{"type": "bass_drop", "offset_sec": 0.12, "volume": 0.85}],
                    },
                },
                {
                    "shot_id": "B02-S01",
                    "beat_id": "B02",
                    "shot_kind": "motion_graphic",
                    "source_asset": None,
                    "timeline_duration_sec": 2.0,
                    "motion_spec": {
                        "template_id": "stage_reveal_glass_v1",
                        "visual_metaphor": "3D 悬浮玻璃舞台承载完整控制台掠光亮相",
                        "stage_container": "glass_browser_3d",
                        "camera_rig": "orbit_reveal",
                        "lookdev_preset": "obsidian_neon_dark",
                        "props": {
                            "headline": "一站式确定性编排",
                            "screenshot_asset": "product_dashboard.png",
                            "accent_color": "#38BDF8",
                        },
                        "sfx_cues": [{"type": "whoosh", "offset_sec": 0.05, "volume": 0.72}],
                    },
                },
                {
                    "shot_id": "B03-S01",
                    "beat_id": "B03",
                    "shot_kind": "motion_graphic",
                    "source_asset": None,
                    "timeline_duration_sec": 2.0,
                    "motion_spec": {
                        "template_id": "macro_cursor_click_v1",
                        "visual_metaphor": "微距虚拟光标弹簧点击核心按钮并放大细节",
                        "stage_container": "macro_magnifier",
                        "camera_rig": "macro_cursor_focus",
                        "lookdev_preset": "obsidian_neon_dark",
                        "props": {
                            "headline": "一键触发终片门禁",
                            "screenshot_asset": "product_dashboard.png",
                            "focus_x": 0.55,
                            "focus_y": 0.46,
                            "accent_color": "#38BDF8",
                        },
                        "sfx_cues": [{"type": "ui_click", "offset_sec": 0.84, "volume": 0.85}],
                    },
                },
            ]
        },
        "notes": "Real Remotion MotionStudio E2E integration blueprint",
    }
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False)


@unittest.skipUnless(
    MOTION_STUDIO_CLI.is_file() and MOTION_STUDIO_MODULES.is_dir(),
    "未安装外部 D:\\soft\\MotionStudio，跳过真实 Remotion 渲染联调测试",
)
class TestMotionStudioRealRender(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vew-motion-real-")
        self.root = Path(self._tmp.name)
        self.media_dir = self.root / "media-input"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        _generate_highres_ui_screenshot(self.media_dir / "product_dashboard.png")
        _generate_voice_wav(self.media_dir / "voice.wav")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_real_motion_studio_3shot_launch_render(self) -> None:
        """真实调用 D:\\soft\\MotionStudio 渲染 3 镜宣发成片并校验动态帧变化与 FINAL_ARTIFACT_GATE。"""
        ws = self.root / "MS01-real-launch"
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
                "--aspect",
                "9:16",
                "--goal",
                "MotionStudio 真实渲染 3 镜宣发成片",
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        mock_bp = self.root / "real-launch-bp.json"
        mock_bp.write_text(
            json.dumps([_build_real_launch_blueprint("MS01-real-launch")], ensure_ascii=False),
            encoding="utf-8",
        )

        t0 = time.perf_counter()
        proc_run = _run(
            [sys.executable, str(CLI_PATH), "run", "--workspace", str(ws), "--json"],
            env_extra={"VEW_LLM_MOCK_FILE": str(mock_bp)},
        )
        elapsed_sec = round(time.perf_counter() - t0, 2)
        self.assertEqual(proc_run.returncode, 0, f"STDOUT:\n{proc_run.stdout}\nSTDERR:\n{proc_run.stderr}")

        status_obj = json.loads(proc_run.stdout)
        self.assertEqual(status_obj["status"], STATUS_COMPLETED)

        prod_dir = ws / "video-workflow" / "production"
        mg_manifest = json.loads((prod_dir / "motion-graphics-manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(mg_manifest["external_cli_used"], "应使用真实外部 MotionStudio CLI")
        self.assertEqual(mg_manifest["rendered_count"], 3)
        self.assertGreaterEqual(mg_manifest["total_sfx_cues"], 3)

        # 验证 sfx-cues.json 包含合并后的物理音效且全部存在真实音频文件
        sfx_doc = json.loads((prod_dir / "sfx-cues.json").read_text(encoding="utf-8"))
        sfx_types = {c["type"] for c in sfx_doc["cues"]}
        self.assertTrue({"bass_drop", "whoosh", "ui_click"}.issubset(sfx_types))
        self.assertTrue(all(Path(c["path"]).is_file() for c in sfx_doc["cues"]))

        # 验证成片 MP4 物理规格与 FINAL_ARTIFACT_GATE
        final_mp4 = ws / "output" / "MS01-real-launch_V1.mp4"
        self.assertTrue(final_mp4.is_file())
        probe = summarize_ffprobe(final_mp4)
        self.assertEqual(probe["width"], 1080)
        self.assertEqual(probe["height"], 1920)
        self.assertAlmostEqual(probe["fps"], 24.0, delta=0.1)
        self.assertAlmostEqual(probe["duration_sec"], 5.8, delta=0.35)

        gate_doc = json.loads((prod_dir / "final-artifact-gate-result.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(gate_doc["verdict"], "PASS", json.dumps(gate_doc, ensure_ascii=False, indent=2))
        self.assertEqual(gate_doc["checks"]["BLACK_BAR_QA"], "PASS")
        self.assertEqual(gate_doc["checks"]["AUDIO_LOUDNESS_QA"], "PASS")

        # 抽帧动态性校验：确保同一镜头内不同时间点画面持续变化（非静态占位图）
        frame_dir = self.root / "motion-frames"
        frame_dir.mkdir(exist_ok=True)
        h_s1_a = _extract_frame_hash(final_mp4, 0.2, frame_dir / "s1_a.png")
        h_s1_b = _extract_frame_hash(final_mp4, 1.0, frame_dir / "s1_b.png")
        h_s2_a = _extract_frame_hash(final_mp4, 2.0, frame_dir / "s2_a.png")
        h_s2_b = _extract_frame_hash(final_mp4, 3.0, frame_dir / "s2_b.png")
        h_s3_a = _extract_frame_hash(final_mp4, 4.0, frame_dir / "s3_a.png")
        h_s3_b = _extract_frame_hash(final_mp4, 5.2, frame_dir / "s3_b.png")
        self.assertNotEqual(h_s1_a, h_s1_b, "镜头 1 particle_metaphor 应存在动态帧变化")
        self.assertNotEqual(h_s2_a, h_s2_b, "镜头 2 glass_browser_3d 应存在动态帧变化")
        self.assertNotEqual(h_s3_a, h_s3_b, "镜头 3 macro_magnifier 应存在动态帧变化")
        self.assertEqual(len({h_s1_a, h_s1_b, h_s2_a, h_s2_b, h_s3_a, h_s3_b}), 6)

        print(f"\n=== Real MotionStudio 3-Shot E2E Render Completed in {elapsed_sec}s ===")
        print(json.dumps(probe, ensure_ascii=False, indent=2))
        print("=== FINAL_ARTIFACT_GATE ===")
        print(json.dumps({"verdict": gate_doc["verdict"], "checks": gate_doc["checks"]}, ensure_ascii=False, indent=2))
        print("=== Dynamic Frame Hashes (6 distinct frames verified) ===")
        print(json.dumps([h_s1_a[:12], h_s1_b[:12], h_s2_a[:12], h_s2_b[:12], h_s3_a[:12], h_s3_b[:12]]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
