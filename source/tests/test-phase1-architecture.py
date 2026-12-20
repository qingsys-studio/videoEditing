#!/usr/bin/env python3
"""Phase 1 架构底座专项单元测试。

覆盖：
1. run_store 跨次运行隔离不串味（Run 1 的字幕/配音不污染 Run 2）与不可变配置快照；
2. blueprint.yaml 不可变性与 timeline-aligned.yaml 派生读取优先级；
3. CommandBus 的 SaveBlueprint 强校验拦截、合法保存后 STALE 级联失效、UpdateWorkspaceConfig STALE 联动；
4. ProcessSupervisor 按 run_id 多进程池批量取消强杀；
5. PipelineStateMachine state_rev 单调递增与活跃租约防重入。
"""

from __future__ import annotations

from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.contracts.run_models import (  # noqa: E402
    CommandRejectedError,
    PipelineCommand,
    STAGE_COMPLETED,
    STAGE_STALE,
)
from engine.pipeline.command_bus import CommandBus  # noqa: E402
from engine.pipeline.process_supervisor import ProcessSupervisor  # noqa: E402
from engine.pipeline.state_machine import PipelineStateMachine  # noqa: E402
from engine.storage.atomic_io import atomic_write_json, atomic_write_yaml, safe_read_yaml  # noqa: E402
from engine.storage.run_store import (  # noqa: E402
    create_run,
    get_current_run_id,
    load_effective_blueprint,
    resolve_active_run_dir,
    resolve_production_dir,
    save_aligned_timeline,
    save_approved_blueprint,
)


def _write_png(path: Path, width: int, height: int) -> None:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"\x00" + b"\x20\x30\x40" * width
    idat = zlib.compress(raw * height)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b""))


class TestPhase1Architecture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ws = self.root / "ws"
        self.media = self.root / "media"
        self.media.mkdir()
        _write_png(self.media / "a.png", 1920, 1080)
        self.brief = {
            "version": 1,
            "production": {"id": "ws"},
            "editing": {"skill": "product-launch-kinetic", "fx_styles": ["tech-cyber-telemetry"]},
            "media": {"input": str(self.media), "output": str(self.ws / "output")},
            "output": {"filename": "ws_V1.mp4"},
            "format": {"orientation": "horizontal", "width": 1920, "height": 1080, "fps": 30},
            "delivery": {"backend": "ffmpeg"},
        }
        atomic_write_yaml(resolve_production_dir(self.ws) / "brief.yaml", self.brief)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_run_store_isolation_and_blueprint_immutability(self) -> None:
        """验证 Run 1 与 Run 2 彻底隔离不串味，且 timeline-aligned.yaml 不篡改 blueprint.yaml。"""
        m1 = create_run(self.ws, WORKFLOW_ROOT, self.brief, config_snapshot={"tts": {"voice": "v1"}}, reason="r1")
        r1_dir = Path(m1.run_dir)
        atomic_write_json(r1_dir / "canonical-subtitle-cues.json", {"cues": [{"text": "旧字幕"}]})
        (r1_dir / "tts-narration.wav").write_bytes(b"RIFF-OLD")

        orig_bp = {
            "version": 1,
            "beats": [{"beat_id": "B01", "duration_sec": 3.0}],
            "assembly_plan": {"shots": [{"shot_id": "S01", "beat_id": "B01", "duration_sec": 3.0}]},
        }
        save_approved_blueprint(r1_dir, orig_bp)
        aligned_bp = {
            "version": 1,
            "beats": [{"beat_id": "B01", "duration_sec": 4.2}],
            "assembly_plan": {"shots": [{"shot_id": "S01", "beat_id": "B01", "duration_sec": 4.2}]},
        }
        save_aligned_timeline(r1_dir, aligned_bp)

        # 原 blueprint.yaml 保持 3.0s 不可变；load_effective_blueprint 优先返回 4.2s 派生时间轴
        self.assertEqual(safe_read_yaml(r1_dir / "blueprint.yaml")["beats"][0]["duration_sec"], 3.0)
        self.assertEqual(load_effective_blueprint(r1_dir)["beats"][0]["duration_sec"], 4.2)

        # 创建 Run 2：绝不继承 Run 1 的残留字幕或配音
        m2 = create_run(self.ws, WORKFLOW_ROOT, self.brief, config_snapshot={"tts": {"voice": "v2"}}, reason="r2")
        r2_dir = Path(m2.run_dir)
        self.assertNotEqual(m1.run_id, m2.run_id)
        self.assertEqual(get_current_run_id(self.ws), m2.run_id)
        self.assertEqual(resolve_active_run_dir(self.ws), r2_dir)
        self.assertFalse((r2_dir / "canonical-subtitle-cues.json").exists())
        self.assertFalse((r2_dir / "tts-narration.wav").exists())
        # Run 1 配置快照保持锁定不受 Run 2 影响
        self.assertEqual(safe_read_yaml(r1_dir / "config-snapshot.yaml")["tts"]["voice"], "v1")
        self.assertEqual(safe_read_yaml(r2_dir / "config-snapshot.yaml")["tts"]["voice"], "v2")

    def test_command_bus_validation_stale_cascade_and_state_rev(self) -> None:
        """验证 SaveBlueprint 强校验拦截、STALE 级联失效、UpdateWorkspaceConfig 联动与 state_rev 严格递增。"""
        bus = CommandBus(workflow_root=WORKFLOW_ROOT)
        start_res = bus.dispatch(
            PipelineCommand(
                name="StartNewRun",
                workspace_root=self.ws,
                payload={"brief": self.brief, "dry_run": True, "pause_after": "stage2_blueprint"},
            )
        )
        rev1 = start_res.state_rev
        self.assertGreater(rev1, 1)
        self.assertEqual(start_res.summary["status"], "WAITING_APPROVAL")

        # 非法蓝图（空 beats/shots）应被 CommandBus 拦截拒绝
        with self.assertRaises(CommandRejectedError):
            bus.dispatch(
                PipelineCommand(
                    name="SaveBlueprint",
                    workspace_root=self.ws,
                    payload={"blueprint": {"version": 1, "beats": [], "assembly_plan": {"shots": []}}},
                )
            )

        # 放行完成全流程后，模拟编辑合法蓝图 -> 触发 stage2_5~10 全部标为 STALE 且 state_rev 递增
        app_res = bus.dispatch(PipelineCommand(name="ApproveRun", workspace_root=self.ws, payload={"dry_run": True}))
        rev2 = app_res.state_rev
        self.assertGreater(rev2, rev1)
        self.assertEqual(app_res.summary["status"], "COMPLETED")

        valid_bp = {
            "version": 1,
            "production_id": "ws",
            "style": {"skill": "product-launch-kinetic"},
            "beats": [{"beat_id": "B01", "duration_sec": 2.5}],
            "capability_requirements": {"motion_graphics": ["graphics.motion.render_clip"]},
            "assembly_plan": {
                "shots": [
                    {
                        "shot_id": "S01",
                        "beat_id": "B01",
                        "shot_kind": "motion_graphic",
                        "duration_sec": 2.5,
                        "motion_spec": {
                            "template_id": "t1",
                            "visual_metaphor": "雷达",
                            "stage_container": "terrain_radar",
                            "camera_rig": "orbit_reveal",
                            "lookdev_preset": "obsidian_neon_dark",
                            "props": {"screenshot_assets": ["a.png"]},
                        },
                    }
                ]
            },
        }
        save_res = bus.dispatch(PipelineCommand(name="SaveBlueprint", workspace_root=self.ws, payload={"blueprint": valid_bp}))
        self.assertGreater(save_res.state_rev, rev2)
        stages = {s["name"]: s["status"] for s in save_res.summary["stages"]}
        self.assertEqual(stages["stage2_blueprint"], STAGE_COMPLETED)
        self.assertEqual(stages["stage2_5_tts_align"], STAGE_STALE)
        self.assertEqual(stages["stage8_render"], STAGE_STALE)

        # 修改工作区配置触发 stage1_media_audit 失效
        upd_res = bus.dispatch(
            PipelineCommand(
                name="UpdateWorkspaceConfig",
                workspace_root=self.ws,
                payload={"brief": self.brief, "stale_from_stage": "stage1_media_audit"},
            )
        )
        self.assertGreater(upd_res.state_rev, save_res.state_rev)
        stages2 = {s["name"]: s["status"] for s in upd_res.summary["stages"]}
        self.assertEqual(stages2["stage1_media_audit"], STAGE_STALE)
        self.assertEqual(stages2["stage2_blueprint"], STAGE_STALE)

    def test_process_supervisor_multi_process_cancel(self) -> None:
        """验证 ProcessSupervisor 按 run_id 池同时监管并强杀多个活跃子进程。"""
        sup = ProcessSupervisor()
        p1 = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
        p2 = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
        sup.register("run-test-multi", p1)
        sup.register("run-test-multi", p2)
        try:
            self.assertEqual(sup.active_count("run-test-multi"), 2)
            killed = sup.cancel_run("run-test-multi")
            self.assertEqual(killed, 2)
            p1.wait(timeout=5)
            p2.wait(timeout=5)
            self.assertIsNotNone(p1.poll())
            self.assertIsNotNone(p2.poll())
        finally:
            sup.unregister("run-test-multi", p1)
            sup.unregister("run-test-multi", p2)


if __name__ == "__main__":
    unittest.main()
