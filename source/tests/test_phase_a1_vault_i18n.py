"""Phase A1 回归与架构验证单测：Vault->Campaign->Run 三层隔离、软删除保护、旧工作区迁移与双语 ui_locale。"""

from __future__ import annotations

from pathlib import Path
import json
import sys
import tempfile
import unittest

import yaml

WF_ROOT = Path(__file__).resolve().parents[1] / "payload" / "video-workflow"
if str(WF_ROOT) not in sys.path:
    sys.path.insert(0, str(WF_ROOT))

from engine.api.app import StudioAppContext
from engine.api.routes_settings import get_health, save_settings
from engine.api.routes_vault_campaign import (
    get_vault_overview,
    handle_create_campaign,
    handle_migrate_vault,
    handle_switch_campaign,
)
from engine.storage.vault_migrator import detect_workspace_layout
from engine.storage.vault_store import (
    compute_file_sha256,
    index_vault_media,
    init_or_load_vault,
    load_asset_index,
    load_perception_curve,
    save_perception_curve,
    upsert_asset_visual_analysis,
)


class TestPhaseA1VaultAndI18n(unittest.TestCase):
    def test_vault_sha256_reuse_soft_delete_and_sequence_groups(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            vroot = Path(td) / "island_vault"
            init_or_load_vault(vroot, name="灵动岛产品库")
            media_dir = vroot / "media"
            # 创建 3 张连拍 PNG + 1 张独立海报
            (media_dir / "island_01.png").write_bytes(b"PNG_FRAME_1")
            (media_dir / "island_02.png").write_bytes(b"PNG_FRAME_2")
            (media_dir / "island_03.png").write_bytes(b"PNG_FRAME_3")
            (media_dir / "hero_cover.png").write_bytes(b"PNG_HERO")

            idx1 = index_vault_media(vroot, cache_objects=True)
            self.assertEqual(len(idx1["assets"]), 4)
            # 1. 自动识别连拍分组（3 张 island_* 自动归组，hero_cover 不混入）
            self.assertEqual(len(idx1["sequence_groups"]), 1)
            self.assertEqual(idx1["sequence_groups"][0]["filenames"], ["island_01.png", "island_02.png", "island_03.png"])

            # 2. 写入视觉识意 + 外置逐帧感知曲线，验证再次索引 100% 复用零覆盖
            h1 = compute_file_sha256(media_dir / "island_01.png")
            self.assertTrue(
                upsert_asset_visual_analysis(
                    vroot,
                    h1,
                    semantic_description="灵动岛展开通知状态",
                    visual_analysis={"surface_tone": "dark_obsidian", "roi_boxes": []},
                    width=1920,
                    height=1080,
                )
            )
            curve_rel = save_perception_curve(vroot, h1, {"fps": 8, "diff_boxes": [[0.4, 0.05, 0.2, 0.1]]})
            self.assertTrue((vroot / curve_rel).is_file())
            self.assertEqual(load_perception_curve(vroot, h1)["fps"], 8)

            # 3. 模拟用户删除原图 -> 索引标记 soft_deleted=True，但 cache/objects/ 软保护文件仍完好存在
            (media_dir / "island_01.png").unlink()
            idx2 = index_vault_media(vroot, cache_objects=True)
            e1 = idx2["assets"][h1]
            self.assertTrue(e1["soft_deleted"])
            self.assertEqual(e1["semantic_description"], "灵动岛展开通知状态")
            self.assertTrue((vroot / e1["cached_object_rel"]).is_file())

    def test_multi_campaign_isolation_and_legacy_migration(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "legacy_proj"
            prod = ws / "video-workflow" / "production"
            media = ws / "media"
            prod.mkdir(parents=True)
            media.mkdir(parents=True)
            (media / "shot_a.png").write_bytes(b"LEGACY_SHOT_A")

            (prod / "brief.yaml").write_text(
                yaml.safe_dump(
                    {
                        "production_id": "my_ledger",
                        "media": {"input": str(media)},
                        "editing": {"skill": "cinema-director-vibe", "fx_styles": ["tech-cyber-telemetry"]},
                        "format": {"aspect_mode": "16:9"},
                    },
                    allow_unicode=True,
                ),
                encoding="utf-8",
            )
            (prod / "media-audit.json").write_text(
                json.dumps(
                    {
                        "assets": {
                            "image": [
                                {
                                    "filename": "shot_a.png",
                                    "semantic_description": "台账系统财务总览界面",
                                    "width": 1920,
                                    "height": 1080,
                                }
                            ],
                            "video": [],
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            self.assertEqual(detect_workspace_layout(ws), "legacy_v1")
            ctx = StudioAppContext(workflow_root=WF_ROOT, default_workspace=ws)
            mig = handle_migrate_vault(ctx)
            self.assertTrue(mig["ok"])
            self.assertEqual(mig["migration"]["reused_vision_count"], 1)
            self.assertEqual(detect_workspace_layout(ws), "vault_v2")

            # 创建第二个英文出海企划并切换，验证与 default 企划完全隔离
            c2 = handle_create_campaign(
                ctx,
                {"name": "ProductHunt Launch EN", "aspect": "16:9", "content_locale": "en-US"},
            )
            self.assertEqual(c2["campaign"]["content_locale"], "en-US")
            ov = get_vault_overview(ctx)
            self.assertEqual(len(ov["campaigns"]), 2)
            self.assertEqual(ov["active_campaign"]["campaign_id"], c2["campaign"]["campaign_id"])

            sw = handle_switch_campaign(ctx, {"campaign_id": "default"})
            self.assertEqual(sw["campaign"]["campaign_id"], "default")
            # 确认共享索引里已有识意仍然保留
            idx = load_asset_index(ws)
            descs = [v.get("semantic_description") for v in idx["assets"].values()]
            self.assertIn("台账系统财务总览界面", descs)

    def test_ui_locale_persistence_and_health(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_wf = Path(td) / "wf"
            (fake_wf / "runtime").mkdir(parents=True)
            ctx = StudioAppContext(workflow_root=fake_wf, default_workspace=None)
            self.assertEqual(get_health(ctx)["ui_locale"], "zh-CN")
            res = save_settings(ctx, {"ui_locale": "en-US"})
            self.assertEqual(res["health"]["ui_locale"], "en-US")
            self.assertEqual(get_health(ctx)["ui_locale"], "en-US")
            res2 = save_settings(ctx, {"ui_locale": "zh-CN"})
            self.assertEqual(res2["health"]["ui_locale"], "zh-CN")


if __name__ == "__main__":
    unittest.main()
