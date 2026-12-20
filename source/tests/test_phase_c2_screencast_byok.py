"""Phase C2 专项单元测试：零 GPU 录屏智能精剪计划/过滤器 + 高情感 BYOK TTS 预设与脱敏持久化。"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
ENGINE_PARENT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(ENGINE_PARENT) not in sys.path:
    sys.path.insert(0, str(ENGINE_PARENT))

from engine.api.app import StudioAppContext  # noqa: E402
from engine.api.routes_settings import get_settings, save_settings  # noqa: E402
from engine.audio.byok_presets import (  # noqa: E402
    create_byok_tts_provider,
    list_byok_tts_presets,
)
from engine.contracts.perception_models import (  # noqa: E402
    SegmentRecommendation,
    SequenceFrameAnalysis,
)
from engine.renderers.ffmpeg.screencast_editor import (  # noqa: E402
    build_ffmpeg_filter_complex,
    build_screencast_filter_plan,
)


class PhaseC2ScreencastAndByokTests(unittest.TestCase):
    def test_screencast_filter_plan_trims_dead_air_and_crops_highlight(self) -> None:
        analysis = SequenceFrameAnalysis(
            source_id="rec_island_demo",
            source_kind="video_clip",
            sample_fps=8.0,
            grid_width=64,
            grid_height=36,
            duration_sec=10.0,
            frame_count=80,
            segments=[
                # 3.0s 静止死水段 -> 自动裁成 0.25s 呼吸锚点
                SegmentRecommendation(t_start=0.0, t_end=3.0, motion_kind="static", action="trim_or_fastforward", suggested_speed=4.0),
                # 局部交互高光段 -> 1.0x 原速 + 安全聚焦裁切框
                SegmentRecommendation(
                    t_start=3.0,
                    t_end=6.0,
                    motion_kind="local_interaction",
                    action="keep_focus",
                    suggested_speed=1.0,
                    focus_bbox=[0.35, 0.12, 0.28, 0.18],
                ),
                # 连续滚动段 -> 1.25x 平滑跟拍
                SegmentRecommendation(t_start=6.0, t_end=9.0, motion_kind="scroll", action="smooth_follow", suggested_speed=1.25),
            ],
        )

        slices = build_screencast_filter_plan(analysis)
        self.assertEqual(len(slices), 3)
        self.assertAlmostEqual(slices[0].t_end - slices[0].t_start, 0.25, places=3)
        self.assertEqual(slices[1].speed, 1.0)
        self.assertIsNotNone(slices[1].crop_norm)
        self.assertEqual(slices[2].speed, 1.25)

        fc = build_ffmpeg_filter_complex(slices, width=1920, height=1080, fps=30)
        self.assertIn("flags=lanczos:out_color_matrix=bt709", fc)
        self.assertIn("crop=iw*", fc)
        self.assertIn("concat=n=3:v=1:a=0[vout]", fc)

    def test_byok_tts_presets_factory_and_masked_settings_persistence(self) -> None:
        presets = list_byok_tts_presets()
        ids = {p["provider_id"] for p in presets}
        self.assertTrue({"edge_tts", "fish_audio", "doubao_tts", "cosyvoice"}.issubset(ids))

        self.assertIsNone(create_byok_tts_provider({"provider": "edge_tts"}))
        fish = create_byok_tts_provider({"provider": "fish_audio", "api_key": "sk-fish-12345678"})
        self.assertIsNotNone(fish)
        self.assertEqual(fish.provider_id, "fish_audio")

        with tempfile.TemporaryDirectory() as td:
            wf_root = Path(td) / "wf"
            (wf_root / "runtime").mkdir(parents=True, exist_ok=True)
            ctx = StudioAppContext(workflow_root=wf_root, default_workspace=None)

            save_settings(
                ctx,
                {
                    "tts": {
                        "byok": {
                            "provider": "fish_audio",
                            "api_url": "https://api.fish.audio/v1/tts",
                            "api_key": "sk-fish-secret-998877",
                            "voice_id": "actor_warm_01",
                        }
                    }
                },
            )
            st1 = get_settings(ctx)
            self.assertEqual(st1["tts"]["byok"]["provider"], "fish_audio")
            self.assertTrue(st1["tts"]["byok"]["api_key_set"])
            self.assertNotIn("998877", st1["tts"]["byok"]["api_key_masked"])

            # 二次保存不重填 Key 时必须保留已有密钥
            save_settings(ctx, {"tts": {"byok": {"provider": "fish_audio", "voice_id": "actor_warm_02"}}})
            st2 = get_settings(ctx)
            self.assertTrue(st2["tts"]["byok"]["api_key_set"])
            self.assertEqual(st2["tts"]["byok"]["voice_id"], "actor_warm_02")


if __name__ == "__main__":
    unittest.main()
