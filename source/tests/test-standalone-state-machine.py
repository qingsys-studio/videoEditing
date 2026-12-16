#!/usr/bin/env python3
"""独立引擎状态机与 CLI 单元测试。

覆盖场景：
1. 风格注册表优先级（video-workflow/styles 优先）与 .cursor/skills/video-editing 向后兼容。
2. cli.py list-styles 与 cli.py init 工作区初始化及防覆盖保护。
3. cli.py run --pause-after stage2_blueprint --dry-run 自动挂起门禁与禁止 resume 绕过。
4. cli.py approve 放行恢复直至 COMPLETED，验证 stage4_5_motion_graphics 默认跳过与 status --json。
5. 单阶段模拟失败后的 Fail Closed（记录异常堆栈与耗时，不推进后续阶段）与 resume 断点续跑。
"""

from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
SOURCE_ROOT = TESTS_DIR.parent
WORKFLOW_ROOT = SOURCE_ROOT / "payload" / "video-workflow"
CLI_PATH = WORKFLOW_ROOT / "cli.py"

if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.stage_handlers import build_default_handlers  # noqa: E402
from engine.state_machine import (  # noqa: E402
    PIPELINE_STAGES,
    STAGE_COMPLETED,
    STAGE_FAILED,
    STAGE_PENDING,
    STAGE_SKIPPED,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_IDLE,
    STATUS_WAITING_APPROVAL,
    InvalidStateTransitionError,
    PipelineStateMachine,
    StageResult,
)
from engine.style_registry import discover_styles, resolve_style  # noqa: E402


def _run_cli(*cli_args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *cli_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


class TestStandaloneStateMachine(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vew-standalone-sm-")
        self.root = Path(self._tmp.name)
        self.media_dir = self.root / "media-input"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        # 创建只读测试素材样本
        (self.media_dir / "clip01.mp4").write_bytes(b"fake-mp4-bytes")
        (self.media_dir / "narration.wav").write_bytes(b"fake-wav-bytes")
        (self.media_dir / "script.txt").write_text("测试旁白文案。", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_style_registry_priority_and_legacy_fallback(self) -> None:
        """验证独立 styles/ 优先，且在仅存在 .cursor/skills/video-editing 时向后兼容。"""
        desc = resolve_style("observational-info-short", workflow_root=WORKFLOW_ROOT)
        self.assertEqual(desc.style_id, "observational-info-short")
        self.assertEqual(desc.source_kind, "standalone_styles")
        self.assertIn("styles", desc.root_dir.parts)

        # 构造一个仅存在于 .cursor/skills/video-editing 下的模拟旧风格
        legacy_ws = self.root / "legacy-ws"
        legacy_style_dir = legacy_ws / ".cursor" / "skills" / "video-editing" / "legacy-demo-style"
        legacy_style_dir.mkdir(parents=True, exist_ok=True)
        (legacy_style_dir / "SKILL.md").write_text(
            "---\nname: legacy-demo-style\ndisplay_name: 旧版兼容风格\n---\n# Legacy\n",
            encoding="utf-8",
        )
        (legacy_style_dir / "style-profile.yaml").write_text(
            "schema_version: 1\nstyle_id: legacy-demo-style\nidentity:\n  name: 旧版兼容风格\n",
            encoding="utf-8",
        )
        (legacy_style_dir / "capability-policy.yaml").write_text(
            "schema_version: 1\nstyle_id: legacy-demo-style\n",
            encoding="utf-8",
        )

        legacy_desc = resolve_style(
            "legacy-demo-style",
            workspace_root=legacy_ws,
            workflow_root=WORKFLOW_ROOT,
        )
        self.assertEqual(legacy_desc.source_kind, "legacy_cursor_skills")
        self.assertEqual(legacy_desc.display_name, "旧版兼容风格")

        all_ids = [d.style_id for d in discover_styles(workspace_root=legacy_ws, workflow_root=WORKFLOW_ROOT)]
        self.assertIn("observational-info-short", all_ids)
        self.assertIn("legacy-demo-style", all_ids)

    def test_02_cli_init_pause_approve_and_status_json(self) -> None:
        """端到端测试 list-styles -> init -> run(--pause-after) -> approve -> status --json。"""
        # 1. list-styles --json
        proc_list = _run_cli("list-styles", "--json")
        self.assertEqual(proc_list.returncode, 0, proc_list.stderr)
        list_payload = json.loads(proc_list.stdout)
        self.assertTrue(any(s["style_id"] == "observational-info-short" for s in list_payload["styles"]))

        # 2. init
        ws = self.root / "N99-demo-prod"
        proc_init = _run_cli(
            "init",
            "--workspace",
            str(ws),
            "--style",
            "observational-info-short",
            "--media",
            str(self.media_dir),
            "--json",
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)
        init_payload = json.loads(proc_init.stdout)
        self.assertEqual(init_payload["status"], STATUS_IDLE)
        self.assertTrue(Path(init_payload["brief_path"]).is_file())
        self.assertTrue(Path(init_payload["state_path"]).is_file())

        # 二次 init 无 --force 必须 Fail Closed
        proc_init_dup = _run_cli(
            "init",
            "--workspace",
            str(ws),
            "--style",
            "observational-info-short",
            "--media",
            str(self.media_dir),
        )
        self.assertNotEqual(proc_init_dup.returncode, 0)

        # 3. run --pause-after stage2_blueprint --dry-run
        proc_run = _run_cli(
            "run",
            "--workspace",
            str(ws),
            "--pause-after",
            "stage2_blueprint",
            "--dry-run",
            "--json",
        )
        self.assertEqual(proc_run.returncode, 0, proc_run.stderr)
        paused_status = json.loads(proc_run.stdout)
        self.assertEqual(paused_status["status"], STATUS_WAITING_APPROVAL)
        self.assertEqual(paused_status["current_stage"], "stage2_blueprint")
        self.assertEqual(paused_status["awaiting_approval_stage"], "stage2_blueprint")

        stages_by_name = {s["name"]: s for s in paused_status["stages"]}
        self.assertEqual(stages_by_name["stage0_preflight"]["status"], STAGE_COMPLETED)
        self.assertEqual(stages_by_name["stage1_media_audit"]["status"], STAGE_COMPLETED)
        self.assertEqual(stages_by_name["stage2_blueprint"]["status"], STAGE_COMPLETED)
        self.assertEqual(stages_by_name["stage3_capability_resolution"]["status"], STAGE_PENDING)

        # 挂起审批期间调用 resume 必须被拒绝（不得绕过门禁）
        proc_resume_blocked = _run_cli("resume", "--workspace", str(ws))
        self.assertNotEqual(proc_resume_blocked.returncode, 0)

        # 4. approve 放行并跑完全部剩余阶段
        proc_approve = _run_cli(
            "approve",
            "--workspace",
            str(ws),
            "--note",
            "Owner approved blueprint",
            "--json",
        )
        self.assertEqual(proc_approve.returncode, 0, proc_approve.stderr)
        done_status = json.loads(proc_approve.stdout)
        self.assertEqual(done_status["status"], STATUS_COMPLETED)
        self.assertEqual(done_status["progress"]["completed"], len(PIPELINE_STAGES))
        self.assertEqual(done_status["progress"]["percent"], 100.0)
        self.assertEqual(len(done_status["approvals"]), 1)
        self.assertEqual(done_status["approvals"][0]["stage"], "stage2_blueprint")

        done_by_name = {s["name"]: s for s in done_status["stages"]}
        # stage4_5_motion_graphics 预留钩子默认跳过
        self.assertEqual(done_by_name["stage4_5_motion_graphics"]["status"], STAGE_SKIPPED)
        # 校验产物与 SHA256 快照均已落盘
        self.assertIn("brief.yaml", done_status["snapshots"])
        self.assertIn("edit-blueprint.yaml", done_status["snapshots"])
        self.assertIn("capability-resolution.yaml", done_status["snapshots"])

        # 5. status --json 再次查询一致性
        proc_status = _run_cli("status", "--workspace", str(ws), "--json")
        self.assertEqual(proc_status.returncode, 0, proc_status.stderr)
        st_payload = json.loads(proc_status.stdout)
        self.assertEqual(st_payload["status"], STATUS_COMPLETED)
        self.assertEqual(len(st_payload["stages"]), len(PIPELINE_STAGES))

    def test_03_fail_closed_and_resume_from_breakpoint(self) -> None:
        """验证单阶段模拟失败后的 Fail Closed 落盘与 resume 断点续跑。"""
        ws = self.root / "N99-fail-resume"
        proc_init = _run_cli(
            "init",
            "--workspace",
            str(ws),
            "--style",
            "observational-info-short",
            "--media",
            str(self.media_dir),
        )
        self.assertEqual(proc_init.returncode, 0, proc_init.stderr)

        executed_log: list[str] = []
        fail_once = {"should_fail": True}
        base_handlers = build_default_handlers()

        def wrap_stage(name: str):
            orig = base_handlers[name]

            def _wrapped(ctx, state) -> StageResult:
                executed_log.append(name)
                if name == "stage5_assembly" and fail_once["should_fail"]:
                    fail_once["should_fail"] = False
                    raise RuntimeError("SIMULATED_ASSEMBLY_CRASH")
                return orig(ctx, state)

            return _wrapped

        custom_handlers = {name: wrap_stage(name) for name in PIPELINE_STAGES}
        sm = PipelineStateMachine(
            workspace_root=ws,
            workflow_root=WORKFLOW_ROOT,
            handlers=custom_handlers,
        )

        # 第一次运行在 stage5_assembly 触发 Fail Closed
        failed_state = sm.run(dry_run=True)
        self.assertEqual(failed_state["status"], STATUS_FAILED)
        self.assertEqual(failed_state["current_stage"], "stage5_assembly")
        self.assertIsNotNone(failed_state["last_error"])
        self.assertEqual(failed_state["last_error"]["stage"], "stage5_assembly")
        self.assertIn("SIMULATED_ASSEMBLY_CRASH", failed_state["last_error"]["message"])
        self.assertIn("Traceback", failed_state["last_error"]["traceback"])
        self.assertEqual(failed_state["stages"]["stage5_assembly"]["status"], STAGE_FAILED)
        # 后续阶段必须保持 PENDING（严格 Fail Closed）
        self.assertEqual(failed_state["stages"]["stage6_finishing"]["status"], STAGE_PENDING)
        self.assertEqual(failed_state["stages"]["stage10_closeout"]["status"], STAGE_PENDING)

        # 失败状态下调用 approve 应抛非法状态转换异常
        with self.assertRaises(InvalidStateTransitionError):
            sm.approve()

        # 调用 resume 从断点 stage5_assembly 恢复执行，不得重复跑 stage0~stage4
        executed_before_resume = list(executed_log)
        self.assertEqual(executed_before_resume[-1], "stage5_assembly")

        resumed_state = sm.resume()
        self.assertEqual(resumed_state["status"], STATUS_COMPLETED)
        self.assertIsNone(resumed_state["last_error"])
        self.assertEqual(resumed_state["stages"]["stage5_assembly"]["status"], STAGE_COMPLETED)
        self.assertEqual(resumed_state["stages"]["stage10_closeout"]["status"], STAGE_COMPLETED)

        resumed_slice = executed_log[len(executed_before_resume) :]
        self.assertEqual(resumed_slice[0], "stage5_assembly")
        self.assertNotIn("stage0_preflight", resumed_slice)
        self.assertNotIn("stage3_capability_resolution", resumed_slice)


if __name__ == "__main__":
    unittest.main(verbosity=2)
