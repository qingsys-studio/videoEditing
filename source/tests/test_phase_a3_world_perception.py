"""Phase A3 专项单元测试：WorldSpec v2.1 跨管线契约、cut_hash、LegacyShotAdapter 与 SequenceFrameAnalyzer。"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
ENGINE_PARENT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(ENGINE_PARENT) not in sys.path:
    sys.path.insert(0, str(ENGINE_PARENT))

from engine.contracts.world_spec import (  # noqa: E402
    AssetRef,
    CameraCut,
    CanvasSpec,
    LookdevSpec,
    OverlayTrack,
    SimulationSpec,
    WorldEntity,
    WorldScene,
    WorldSpec,
    compute_cut_hash,
    legacy_blueprint_to_world_spec,
    validate_world_spec,
)
from engine.perception.frame_diff_core import analyze_gray_frames  # noqa: E402
from engine.perception.sequence_analyzer import (  # noqa: E402
    compute_sequence_cache_key,
    load_perception_cache,
    save_perception_cache,
)
from engine.storage.vault_store import init_or_load_vault  # noqa: E402


def _make_gray_frame(
    width: int = 320,
    height: int = 180,
    bg: int = 20,
    rects: list[tuple[int, int, int, int, int]] | None = None,
) -> bytes:
    buf = bytearray([bg] * (width * height))
    for x0, y0, x1, y1, val in rects or []:
        for y in range(max(0, y0), min(height, y1)):
            row = y * width
            for x in range(max(0, x0), min(width, x1)):
                buf[row + x] = val
    return bytes(buf)


class PhaseA3WorldAndPerceptionTests(unittest.TestCase):
    def _build_mixed_pipeline_spec(self) -> WorldSpec:
        return WorldSpec(
            mode="world_multicam",
            canvas=CanvasSpec(width=1920, height=1080, fps=30),
            assets={
                "img_island_01": AssetRef(
                    asset_id="img_island_01",
                    sha256="a" * 64,
                    relative_path="media/island_01.png",
                    kind="image",
                ),
                "vid_demo_01": AssetRef(
                    asset_id="vid_demo_01",
                    sha256="b" * 64,
                    relative_path="media/demo_01.mp4",
                    kind="video_clip",
                    proxy_all_intra=True,
                ),
            },
            scenes=[
                WorldScene(
                    id="scene_pixel_hook",
                    lookdev=LookdevSpec(
                        pipeline="pixel_3d",
                        internal_resolution=[480, 270],
                        profile_rig="Pixel3DRigProfile",
                    ),
                    entities=[WorldEntity(id="actor_carrier", actor_type="voxel_3d", props={"preset": "carrier"})],
                    simulation=SimulationSpec(stepped_actor_fps=12),
                ),
                WorldScene(
                    id="scene_sharp_ui",
                    lookdev=LookdevSpec(
                        pipeline="sharp_2d",
                        internal_resolution=[1920, 1080],
                        profile_rig="Sharp2DRigProfile",
                    ),
                    entities=[
                        WorldEntity(
                            id="actor_ui_seq",
                            actor_type="ui_sequence",
                            props={"asset_refs": ["img_island_01"], "highlight_zoom": 1.35},
                        ),
                        WorldEntity(
                            id="actor_rec",
                            actor_type="video_clip",
                            props={"asset_ref": "vid_demo_01"},
                        ),
                    ],
                ),
            ],
            cuts=[
                CameraCut(
                    cut_id="S01",
                    scene_id="scene_pixel_hook",
                    t_start=0.0,
                    t_end=3.0,
                    target_entity="actor_carrier",
                    framing="establishing_wide",
                ),
                CameraCut(
                    cut_id="S02",
                    scene_id="scene_sharp_ui",
                    t_start=3.0,
                    t_end=7.5,
                    target_entity="actor_ui_seq",
                    framing="focus_diff_bbox",
                    transition_in="whip_pan",
                ),
            ],
            overlay_tracks=[
                OverlayTrack(
                    track_type="subtitle",
                    t_start=0.0,
                    t_end=7.5,
                    style_id="glass_pill",
                    props={"text": "Always crisp 1080P subtitle"},
                )
            ],
        )

    def test_world_spec_mixed_pipeline_and_security_validation(self) -> None:
        spec = self._build_mixed_pipeline_spec()
        ok, errs = validate_world_spec(spec)
        self.assertTrue(ok, f"合法跨管线 WorldSpec 不应报错: {errs}")

        # 注入宿主机绝对路径与未声明 asset_id 必须被严格拦截
        spec.scenes[1].entities[0].props["bad_path"] = r"C:\Users\demo\secret.png"
        spec.scenes[1].entities[0].props["asset_refs"] = ["missing_asset_99"]
        ok2, errs2 = validate_world_spec(spec)
        self.assertFalse(ok2)
        joined = "\n".join(errs2)
        self.assertIn("绝对路径", joined)
        self.assertIn("missing_asset_99", joined)

    def test_cut_hash_isolates_single_scene_edits(self) -> None:
        spec = self._build_mixed_pipeline_spec()
        h_s01_before = compute_cut_hash(spec, "S01")
        h_s02_before = compute_cut_hash(spec, "S02")

        # 仅微调 S02 对应舞台参数，S01 缓存键必须保持完全不变
        spec.scenes[1].entities[0].props["highlight_zoom"] = 1.55
        h_s01_after = compute_cut_hash(spec, "S01")
        h_s02_after = compute_cut_hash(spec, "S02")

        self.assertEqual(h_s01_before, h_s01_after)
        self.assertNotEqual(h_s02_before, h_s02_after)

    def test_legacy_shot_adapter_converts_v066_blueprint(self) -> None:
        legacy_bp = {
            "beats": [
                {
                    "beat_id": "B01",
                    "shots": [
                        {
                            "shot_id": "S01",
                            "stage_container": "ProceduralVoxelBuilder3D",
                            "duration_sec": 3.5,
                            "headline": "像素开场",
                            "narration": "零素材直接起飞",
                        },
                        {
                            "shot_id": "S02",
                            "stage_container": "ROIRevealStage2D",
                            "duration_sec": 4.0,
                            "media_file": "island_01.png",
                            "narration": "高清 UI 局部放大",
                        },
                    ],
                }
            ]
        }
        spec = legacy_blueprint_to_world_spec(legacy_bp)
        ok, errs = validate_world_spec(spec)
        self.assertTrue(ok, f"LegacyShotAdapter 转换结果必须合法: {errs}")
        self.assertEqual(len(spec.scenes), 2)
        self.assertEqual(spec.scenes[0].lookdev.pipeline, "pixel_3d")
        self.assertEqual(spec.scenes[1].lookdev.pipeline, "sharp_2d")
        self.assertGreaterEqual(len(spec.overlay_tracks), 3)

    def test_sequence_analyzer_edge_mask_local_bbox_page_cut_and_scroll(self) -> None:
        base = _make_gray_frame(bg=20)
        # 1. 仅顶部 2% 状态栏时钟跳变（y in [0, 3]）-> 必须被屏蔽判为 static
        status_bar_noise = _make_gray_frame(bg=20, rects=[(0, 0, 320, 4, 240)])
        # 2. 灵动岛局部弹窗展开（x in [100, 220], y in [20, 60]）-> 必须判为 local_interaction 且检出 diff_bbox
        island_popup = _make_gray_frame(bg=20, rects=[(100, 20, 220, 60, 220)])
        # 3. 全局切页（单帧全屏突变后下一帧保持静止）-> 必须判为 page_cut
        page_b = _make_gray_frame(bg=190)
        # 4. 连续 4 帧大面积滚动（每帧整屏位移翻转）-> 必须判为 scroll
        scroll_1 = _make_gray_frame(bg=40)
        scroll_2 = _make_gray_frame(bg=170)
        scroll_3 = _make_gray_frame(bg=60)
        scroll_4 = _make_gray_frame(bg=210)

        frames = [
            base,
            status_bar_noise,  # sample 1: static
            island_popup,      # sample 2: local_interaction
            island_popup,      # sample 3: static
            page_b,            # sample 4: page_cut
            page_b,            # sample 5: static
            scroll_1,          # sample 6: scroll
            scroll_2,          # sample 7: scroll
            scroll_3,          # sample 8: scroll
            scroll_4,          # sample 9: scroll
        ]
        analysis = analyze_gray_frames(frames, source_id="island_seq_test", source_kind="video_clip", sample_fps=8.0)

        self.assertEqual(analysis.samples[0].motion_kind, "static")
        self.assertEqual(analysis.samples[1].motion_kind, "local_interaction")
        self.assertIsNotNone(analysis.samples[1].diff_bbox)
        bx, by, bw, bh = analysis.samples[1].diff_bbox or [0, 0, 0, 0]
        self.assertGreater(bx, 0.25)
        self.assertLess(bx + bw, 0.78)
        self.assertEqual(analysis.samples[3].motion_kind, "page_cut")
        self.assertEqual(analysis.samples[5].motion_kind, "scroll")
        self.assertEqual(analysis.samples[8].motion_kind, "scroll")
        self.assertEqual(len(analysis.focus_trajectory), len(analysis.samples))

        # 验证外置缓存落盘到 Vault/cache/perception/<sha256>.json
        with tempfile.TemporaryDirectory() as td:
            vault = Path(td) / "vault_island"
            init_or_load_vault(vault, name="灵动岛")
            key = compute_sequence_cache_key(["hash_island_01"], sample_fps=8.0)
            rel = save_perception_cache(vault, key, analysis)
            self.assertTrue((vault / rel).is_file())
            reloaded = load_perception_cache(vault, key)
            self.assertIsNotNone(reloaded)
            self.assertEqual(reloaded["source_id"], "island_seq_test")
            compact = analysis.to_compact_summary()
            self.assertEqual(compact["motion_counts"]["local_interaction"], 1)
            self.assertEqual(compact["motion_counts"]["page_cut"], 1)
            self.assertEqual(compact["motion_counts"]["scroll"], 4)


if __name__ == "__main__":
    unittest.main()
