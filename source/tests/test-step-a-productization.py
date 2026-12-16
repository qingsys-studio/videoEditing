#!/usr/bin/env python3
"""Step A 独立产品化前置核心升级单元测试：
1. --aspect auto 素材自适应横竖屏决策（宽屏多数 -> 16:9，竖屏多数 -> 9:16）
2. --burn-subtitles true/false 开关写入 brief.yaml
3. 6 大领域 FX Style Library 完整性与智能推荐校验
"""

from __future__ import annotations

from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest
import zlib

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

import cli  # noqa: E402
from engine.fx_library import (  # noqa: E402
    build_fx_library_prompt_block,
    list_fx_styles,
    recommend_fx_style,
)
from engine.state_machine import PipelineStateMachine  # noqa: E402


def _write_minimal_png(path: Path, width: int, height: int) -> None:
    """生成带真实 IHDR 宽高的最小合法 PNG 文件（零第三方依赖）。"""
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanline = b"\x00" + b"\x20\x30\x40" * width
    idat = zlib.compress(raw_scanline * height)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    path.write_bytes(png)


class TestStepAProductization(unittest.TestCase):
    def test_fx_library_six_domains_complete(self) -> None:
        styles = list_fx_styles(WORKFLOW_ROOT)
        ids = {s.style_id for s in styles}
        expected = {
            "tech-cyber-telemetry",
            "industrial-precision-cad",
            "lifestyle-editorial-warm",
            "kids-playful-papercraft",
            "anime-cel-kinetic",
            "game-hud-voxel-arcade",
        }
        self.assertTrue(expected.issubset(ids), f"缺少预期 FX 风格: {expected - ids}")

        for s in styles:
            self.assertTrue(len(s.load_skill_text()) > 40, f"{s.style_id} fx-skill.md 过短")
            preset = s.load_preset()
            self.assertIn("palette", preset)
            self.assertIn("physics", preset)
            self.assertIn("scene", preset)
            self.assertIn("bg", preset["palette"])
            self.assertIn("damping", preset["physics"])

        # 智能推荐验证
        self.assertEqual(
            recommend_fx_style(WORKFLOW_ROOT, "低空空域 GIS 遥测航迹仿真平台").style_id,
            "tech-cyber-telemetry",
        )
        self.assertEqual(
            recommend_fx_style(WORKFLOW_ROOT, "儿童启蒙绘本积木手作课程").style_id,
            "kids-playful-papercraft",
        )
        self.assertEqual(
            recommend_fx_style(WORKFLOW_ROOT, "二次元动漫番剧高燃速度线").style_id,
            "anime-cel-kinetic",
        )
        prompt_block = build_fx_library_prompt_block(WORKFLOW_ROOT, "auto", "低空仿真")
        self.assertIn("tech-cyber-telemetry", prompt_block)
        self.assertIn("game-hud-voxel-arcade", prompt_block)

    def test_aspect_auto_landscape_and_portrait_and_burn_subtitles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) 宽屏多数 -> 16:9 (1920x1080)
            media_land = root / "media_land"
            media_land.mkdir()
            _write_minimal_png(media_land / "a.png", 1600, 900)
            _write_minimal_png(media_land / "b.png", 1920, 1080)
            _write_minimal_png(media_land / "c.png", 720, 1280)

            ws_land = root / "ws_land"
            rc = cli.main(
                [
                    "init",
                    "--workspace",
                    str(ws_land),
                    "--style",
                    "product-launch-kinetic",
                    "--media",
                    str(media_land),
                    "--aspect",
                    "auto",
                    "--fx-style",
                    "auto",
                    "--burn-subtitles",
                    "false",
                    "--goal",
                    "精密机器人 CAD 硬件工程平台",
                ]
            )
            self.assertEqual(rc, 0)
            brief_land = yaml.safe_load(
                (ws_land / "video-workflow" / "production" / "brief.yaml").read_text(encoding="utf-8")
            )
            self.assertEqual(brief_land["format"]["orientation"], "horizontal")
            self.assertEqual(brief_land["format"]["width"], 1920)
            self.assertEqual(brief_land["format"]["height"], 1080)
            self.assertEqual(brief_land["format"]["aspect_mode"], "auto")
            self.assertFalse(brief_land["features"]["subtitles"])
            self.assertFalse(brief_land["delivery"]["burn_subtitles"])
            self.assertEqual(brief_land["editing"]["fx_style_recommended"], "industrial-precision-cad")

            # 运行 Stage 0~1 验证 media-audit.json 记录宽高与推荐比例
            sm = PipelineStateMachine(workspace_root=ws_land, workflow_root=WORKFLOW_ROOT)
            sm.run(pause_after="stage1_media_audit", dry_run=True)
            audit = json.loads(
                (ws_land / "video-workflow" / "production" / "media-audit.json").read_text(encoding="utf-8")
            )
            self.assertEqual(audit["aspect_recommendation"]["recommended_aspect"], "16:9")
            self.assertEqual(audit["aspect_recommendation"]["landscape_count"], 2)

            # 2) 竖屏多数 -> 9:16 (1080x1920)
            media_port = root / "media_port"
            media_port.mkdir()
            _write_minimal_png(media_port / "p1.png", 1080, 1920)
            _write_minimal_png(media_port / "p2.png", 720, 1280)
            ws_port = root / "ws_port"
            rc2 = cli.main(
                [
                    "init",
                    "--workspace",
                    str(ws_port),
                    "--style",
                    "product-launch-kinetic",
                    "--media",
                    str(media_port),
                    "--aspect",
                    "auto",
                ]
            )
            self.assertEqual(rc2, 0)
            brief_port = yaml.safe_load(
                (ws_port / "video-workflow" / "production" / "brief.yaml").read_text(encoding="utf-8")
            )
            self.assertEqual(brief_port["format"]["orientation"], "vertical")
            self.assertEqual(brief_port["format"]["width"], 1080)
            self.assertEqual(brief_port["format"]["height"], 1920)
            self.assertTrue(brief_port["features"]["subtitles"])


if __name__ == "__main__":
    unittest.main()
