#!/usr/bin/env python3
"""纯 FFmpeg 独立装配与渲染后端端到端成片测试。

验证完整无头出片闭环（无需 Cursor、无需 DaVinci Resolve）：
1. 使用 FFmpeg lavfi (testsrc2 + sine) 现场生成合成实拍素材、旁白与 SFX 音轨。
2. 调用 cli.py init --backend ffmpeg 初始化独立工作区。
3. 注入包含 footage（含 push_in 与 cross_dissolve）+ motion_graphic 混合镜头的 Mock 蓝图。
4. 执行完整 cli.py run（真实渲染，非 --dry-run）直至 COMPLETED。
5. 验证产出 MP4 通过 ffprobe 规格校验、响度校准（-16 LUFS）、黑边检测与 FINAL_ARTIFACT_GATE。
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


def _generate_lavfi_assets(media_dir: Path) -> Path:
    """用 FFmpeg lavfi 生成横屏测试视频、旁白音轨与 SFX 音效。"""
    media_dir.mkdir(parents=True, exist_ok=True)
    clip1 = media_dir / "street_walk.mp4"
    clip2 = media_dir / "shop_door.mp4"
    voice = media_dir / "narration.wav"
    sfx = media_dir / "pop_sfx.wav"

    for out_mp4, dur in ((clip1, "3.0"), (clip2, "3.0")):
        r = _run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-f",
                "lavfi",
                "-i",
                f"testsrc2=size=1280x720:rate=30:duration={dur}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                str(out_mp4),
            ]
        )
        if r.returncode != 0:
            raise RuntimeError(f"lavfi 视频生成失败: {r.stderr}")

    # 旁白音轨：7 秒 440Hz 正弦波（故意偏低 -22dB 以验证 Stage 9 loudnorm 自动修复）
    r_v = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=7.0",
            "-af",
            "volume=-22dB,aformat=channel_layouts=stereo",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(voice),
        ]
    )
    if r_v.returncode != 0:
        raise RuntimeError(f"lavfi 旁白生成失败: {r_v.stderr}")

    # 短音效：0.3 秒 880Hz 提示音
    r_s = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:sample_rate=48000:duration=0.3",
            "-af",
            "volume=-18dB,aformat=channel_layouts=stereo",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(sfx),
        ]
    )
    if r_s.returncode != 0:
        raise RuntimeError(f"lavfi SFX 生成失败: {r_s.stderr}")

    return sfx


def _build_mixed_blueprint_yaml(production_id: str) -> str:
    doc = {
        "version": 1,
        "production_id": production_id,
        "style": {"skill": "observational-info-short"},
        "author_intent": {"global": "端到端 FFmpeg 独立成片测试", "local": []},
        "review_before_edit": False,
        "beats": [
            {
                "beat_id": "B01",
                "narrative_function": "ESTABLISH",
                "source_content_range": "0.0-2.0",
                "visual_intent": "横屏转竖屏满画幅建置镜头",
                "pacing": "medium",
            },
            {
                "beat_id": "B02",
                "narrative_function": "EVIDENCE",
                "source_content_range": "2.0-4.0",
                "visual_intent": "程序化信息卡镜头",
                "pacing": "medium",
            },
            {
                "beat_id": "B03",
                "narrative_function": "REVEAL",
                "source_content_range": "4.0-6.0",
                "visual_intent": "带微推镜与短叠化转场的收尾实拍镜头",
                "pacing": "medium",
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
                    "source_asset": "street_walk.mp4",
                    "source_range": {"in_sec": 0.0, "out_sec": 2.0},
                    "timeline_duration_sec": 2.0,
                },
                {
                    "shot_id": "B02-S01",
                    "beat_id": "B02",
                    "shot_kind": "motion_graphic",
                    "source_asset": None,
                    "timeline_duration_sec": 2.0,
                    "motion_spec": {
                        "template_id": "product_callout_v1",
                        "props": {"headline": "Standalone FFmpeg Engine"},
                    },
                },
                {
                    "shot_id": "B03-S01",
                    "beat_id": "B03",
                    "shot_kind": "footage",
                    "source_asset": "shop_door.mp4",
                    "source_range": {"in_sec": 0.5, "out_sec": 2.5},
                    "timeline_duration_sec": 2.0,
                    "motion": "push_in",
                    "transition_in": "cross_dissolve",
                    "transition_duration_sec": 0.25,
                },
            ]
        },
        "notes": "Mixed footage + motion_graphic E2E test blueprint",
    }
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False)


class TestFFmpegStandaloneRender(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vew-ffmpeg-e2e-")
        self.root = Path(self._tmp.name)
        self.media_dir = self.root / "media-input"
        self.sfx_path = _generate_lavfi_assets(self.media_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_e2e_ffmpeg_standalone_render_and_gate_pass(self) -> None:
        """端到端运行 init(--backend ffmpeg) -> run(真实渲染) -> 验证成片通过 FINAL_ARTIFACT_GATE。"""
        ws = self.root / "N20-ffmpeg-e2e"
        proc_init = _run(
            [
                sys.executable,
                str(CLI_PATH),
                "init",
                "--workspace",
                str(ws),
                "--style",
                "observational-info-short",
                "--media",
                str(self.media_dir),
                "--backend",
                "ffmpeg",
                "--aspect",
                "9:16",
                "--goal",
                "FFmpeg 独立成片端到端验收",
            ]
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        # 写入可选 sfx-cues.json 验证多轨音效混入
        prod_dir = ws / "video-workflow" / "production"
        (prod_dir / "sfx-cues.json").write_text(
            json.dumps({"cues": [{"path": str(self.sfx_path), "start_sec": 2.0, "volume": 0.7}]}, ensure_ascii=False),
            encoding="utf-8",
        )

        # 写入离线 Mock 蓝图响应（无需联网）
        mock_file = self.root / "mock-mixed-bp.json"
        mock_file.write_text(
            json.dumps([_build_mixed_blueprint_yaml("N20-ffmpeg-e2e")], ensure_ascii=False),
            encoding="utf-8",
        )

        # 真实运行整条流水线（非 --dry-run）
        proc_run = _run(
            [sys.executable, str(CLI_PATH), "run", "--workspace", str(ws), "--json"],
            env_extra={"VEW_LLM_MOCK_FILE": str(mock_file)},
        )
        self.assertEqual(proc_run.returncode, 0, f"STDOUT:\n{proc_run.stdout}\nSTDERR:\n{proc_run.stderr}")
        status_obj = json.loads(proc_run.stdout)
        self.assertEqual(status_obj["status"], STATUS_COMPLETED)
        self.assertEqual(status_obj["progress"]["percent"], 100.0)

        # 校验最终成片 MP4 物理规格
        final_mp4 = ws / "output" / "N20-ffmpeg-e2e_V1.mp4"
        self.assertTrue(final_mp4.is_file(), f"未找到最终成片: {final_mp4}")
        probe = summarize_ffprobe(final_mp4)
        self.assertEqual(probe["width"], 1080)
        self.assertEqual(probe["height"], 1920)
        self.assertAlmostEqual(probe["fps"], 24.0, delta=0.1)
        self.assertEqual(probe["video_codec"], "h264")
        self.assertEqual(probe["audio_codec"], "aac")
        self.assertEqual(probe["audio_sample_rate"], 48000)
        self.assertEqual(probe["audio_channels"], 2)
        # 2.0 + 2.0 + 2.0 - 0.25 (xfade) = 5.75s
        self.assertAlmostEqual(probe["duration_sec"], 5.75, delta=0.35)

        # 校验 R2 FINAL_ARTIFACT_GATE 门禁结果
        gate_file = prod_dir / "final-artifact-gate-result.json"
        self.assertTrue(gate_file.is_file(), "缺少 final-artifact-gate-result.json")
        gate_doc = json.loads(gate_file.read_text(encoding="utf-8-sig"))
        self.assertEqual(gate_doc["verdict"], "PASS", json.dumps(gate_doc, ensure_ascii=False, indent=2))
        checks = gate_doc["checks"]
        self.assertEqual(checks["VIDEO_STREAM_PASS"], "PASS")
        self.assertEqual(checks["AUDIO_STREAM_PASS"], "PASS")
        self.assertEqual(checks["FORMAT_PASS"], "PASS")
        self.assertEqual(checks["BLACK_BAR_QA"], "PASS")
        self.assertEqual(checks["AUDIO_LOUDNESS_QA"], "PASS")

        print("\n=== E2E FFmpeg Render ffprobe Summary ===")
        print(json.dumps(probe, ensure_ascii=False, indent=2))
        print("=== E2E FINAL_ARTIFACT_GATE Checks ===")
        print(json.dumps({"verdict": gate_doc["verdict"], "checks": checks}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
