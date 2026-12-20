"""Phase B2 专项单元测试：DIP FrameRendererBridge、WebView2Renderer cut_hash 缓存与默认路由。"""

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

from engine.contracts.renderer_protocol import (  # noqa: E402
    FrameBridgeRenderRequest,
    FrameBridgeRenderResult,
    FrameRendererBridge,
    RENDER_STATUS_CACHED,
    RENDER_STATUS_RENDERED,
    RenderShotRequest,
)
from engine.contracts.scene_dsl import SceneDSL  # noqa: E402
from engine.renderers.registry import build_default_registry  # noqa: E402
from engine.renderers.webview2_renderer import WebView2Renderer  # noqa: E402


class _MockFrameBridge(FrameRendererBridge):
    def __init__(self) -> None:
        self.calls: list[FrameBridgeRenderRequest] = []

    def is_ready(self) -> bool:
        return True

    def render_spec_to_mp4(self, req: FrameBridgeRenderRequest) -> FrameBridgeRenderResult:
        self.calls.append(req)
        req.output_mp4_path.parent.mkdir(parents=True, exist_ok=True)
        # 写入 > 1KB 假 MP4 载荷以触发真实缓存门槛
        req.output_mp4_path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 2048)
        return FrameBridgeRenderResult(
            ok=True,
            output_mp4_path=req.output_mp4_path,
            elapsed_ms=42,
            avg_ms_per_frame=1.4,
        )


class PhaseB2WebView2RendererTests(unittest.TestCase):
    def _make_request(self, work_dir: Path, headline: str = "灵动岛高保真演示") -> RenderShotRequest:
        dsl = SceneDSL(
            shot_id="S01",
            beat_id="B01",
            stage_container="kinetic_headline",
            fx_style="tech-cyber-telemetry",
            camera_motion="orbit_reveal",
            typography={"headline": headline, "subheadline": "1080P 锐利字幕"},
            timing={"duration_sec": 3.0, "fps": 30, "width": 1920, "height": 1080},
        )
        return RenderShotRequest(
            shot_id="S01",
            beat_id="B01",
            dsl=dsl,
            out_clip_path=work_dir / "S01.mp4",
            work_dir=work_dir,
            workspace_root=work_dir,
            workflow_root=ENGINE_PARENT,
            run_id="run_b2_test",
        )

    def test_webview2_renderer_dip_and_cut_hash_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work_dir = Path(td)
            mock_bridge = _MockFrameBridge()
            renderer = WebView2Renderer(bridge=mock_bridge)
            self.assertTrue(renderer.is_available())

            # 首次渲染：必须触发 Bridge 并生成合法 spec JSON
            req1 = self._make_request(work_dir, headline="首版标题")
            res1 = renderer.render_shot(req1)
            self.assertEqual(res1.status, RENDER_STATUS_RENDERED)
            self.assertEqual(res1.render_mode, "webview2_stage_runtime")
            self.assertEqual(len(mock_bridge.calls), 1)
            spec_payload = json.loads(mock_bridge.calls[0].spec_json_path.read_text(encoding="utf-8"))
            self.assertEqual(spec_payload["sceneKind"], "legacy_shot")
            self.assertEqual(spec_payload["shotSpec"]["motion_spec"]["stage_container"], "kinetic_headline")

            # 第二次相同 DSL 渲染：100% 命中 cut_hash 缓存，零重复调用 Bridge
            req2 = self._make_request(work_dir, headline="首版标题")
            res2 = renderer.render_shot(req2)
            self.assertEqual(res2.status, RENDER_STATUS_CACHED)
            self.assertEqual(res2.cache_key, res1.cache_key)
            self.assertEqual(len(mock_bridge.calls), 1)

            # 修改标题后：cut_hash 变化，精确重新渲染
            req3 = self._make_request(work_dir, headline="修订版标题")
            res3 = renderer.render_shot(req3)
            self.assertEqual(res3.status, RENDER_STATUS_RENDERED)
            self.assertNotEqual(res3.cache_key, res1.cache_key)
            self.assertEqual(len(mock_bridge.calls), 2)

    def test_default_registry_prefers_webview2_renderer(self) -> None:
        reg = build_default_registry(workflow_root=ENGINE_PARENT)
        self.assertIn("webview2_stage_runtime", reg.list_ids())
        preferred = reg.resolve_preferred()
        self.assertIsNotNone(preferred)
        self.assertEqual(preferred.renderer_id, "webview2_stage_runtime")


if __name__ == "__main__":
    unittest.main()
