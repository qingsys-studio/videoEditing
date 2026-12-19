"""WP3 专项单元测试：验证 Stage 4.5 主干自动冻结 WorldSpec v2.1 并首选 WebView2Renderer。"""

from __future__ import annotations

from pathlib import Path
import json
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
ENGINE_PARENT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(ENGINE_PARENT) not in sys.path:
    sys.path.insert(0, str(ENGINE_PARENT))

from engine.pipeline.stages.s04_5_motion_graphics import handle_stage4_5_motion_graphics  # noqa: E402
from engine.state_machine import STAGE_COMPLETED, PipelineContext  # noqa: E402
from engine.storage.atomic_io import atomic_write_yaml  # noqa: E402


class WP3PipelineWorldSpecMainlineTests(unittest.TestCase):
    def test_stage4_5_emits_frozen_world_spec_and_prefers_webview2(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws_wp3"
            run_dir = ws / "production" / "runs" / "run_wp3"
            run_dir.mkdir(parents=True, exist_ok=True)
            brief_path = ws / "brief.yaml"
            atomic_write_yaml(
                brief_path,
                {
                    "delivery_backend": "ffmpeg",
                    "features": {"graphics": True},
                    "video": {"aspect": "16:9", "fps": 30},
                },
            )
            atomic_write_yaml(
                run_dir / "blueprint.yaml",
                {
                    "assembly_plan": {
                        "shots": [
                            {
                                "shot_id": "S01",
                                "beat_id": "B01",
                                "shot_kind": "motion_graphic",
                                "stage_container": "kinetic_headline",
                                "duration_sec": 3.0,
                                "headline": "WP3 主干测试",
                                "transition_in": "whip_pan",
                            },
                            {
                                "shot_id": "S02",
                                "beat_id": "B02",
                                "shot_kind": "motion_graphic",
                                "stage_container": "ROIRevealStage2D",
                                "duration_sec": 3.5,
                                "headline": "高清 UI 聚焦",
                                "transition_in": "mask_wipe",
                            },
                        ]
                    }
                },
            )

            ctx = PipelineContext(
                workspace_root=ws,
                workflow_root=ENGINE_PARENT,
                brief_path=brief_path,
                production_dir=run_dir,
                state_path=run_dir / "pipeline-state.json",
                dry_run=True,
                options={},
            )
            res = handle_stage4_5_motion_graphics(ctx, {})
            self.assertEqual(res.status, STAGE_COMPLETED)
            self.assertEqual(res.details.get("preferred_renderer"), "webview2_stage_runtime")

            ws_json = run_dir / "world-spec.json"
            self.assertTrue(ws_json.is_file(), "Stage 4.5 必须产出冻结的 world-spec.json")
            data = json.loads(ws_json.read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], "2.1")
            self.assertEqual(len(data["cuts"]), 2)
            self.assertEqual(data["cuts"][0]["transition_in"], "whip_pan")
            self.assertEqual(data["cuts"][1]["transition_in"], "mask_wipe")


if __name__ == "__main__":
    unittest.main()
