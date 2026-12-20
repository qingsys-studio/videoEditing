#!/usr/bin/env python3
"""Phase 3 架构收官专项验收测试：
1. SceneDSL 强契约校验（拦截非法容器/时长/尺寸）
2. 默认预编译 DSL 路径绝不触发实验性 TSX 代码生成（experimental_custom_tsx 默认关闭）
3. MotionStudio cli.mjs 预编译 Bundle 哈希缓存与本地 HTTP 取图语法检查
4. Stage 1 视觉识意全失败 Fail-Closed 门禁
5. Stage 4.5 占位降级 Fail-Closed 质量门禁（禁止静默放行，显式授权可放行）
6. Stage 7 实质性视频流校验 & Stage 9 缺契约 Fail-Closed 门禁
"""

from __future__ import annotations

from pathlib import Path
from unittest import mock
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.contracts.scene_dsl import build_scene_dsl_from_shot, validate_scene_dsl
from engine.pipeline.stages.s01_media_audit import handle_stage1_media_audit
from engine.pipeline.stages.s04_5_motion_graphics import handle_stage4_5_motion_graphics
from engine.pipeline.stages.s07_prerender_qa import handle_stage7_prerender_qa
from engine.pipeline.stages.s09_post_render_qa import handle_stage9_post_render_qa
from engine.renderers.experimental_tsx_renderer import is_experimental_tsx_enabled, try_generate_experimental_tsx
from engine.renderers.motion_studio_dsl import MotionGraphicsPassResult, MotionShotRenderRecord
from engine.state_machine import PipelineContext
from engine.storage.atomic_io import atomic_write_yaml


class TestPhase3DslAndGates(unittest.TestCase):
    @staticmethod
    def _make_ctx(ws: Path, prod: Path, options: dict | None = None) -> PipelineContext:
        return PipelineContext(
            workspace_root=ws,
            workflow_root=WORKFLOW_ROOT,
            production_dir=prod,
            brief_path=prod / "brief.yaml",
            state_path=prod / "pipeline-state.json",
            dry_run=False,
            options=options or {},
        )

    def test_01_scene_dsl_validation_contract(self) -> None:
        dsl = build_scene_dsl_from_shot(
            shot_id="S01",
            beat_id="B01",
            motion_spec={
                "stage_container": "glass_browser_3d",
                "camera_rig": "spring_dolly_in",
                "lookdev_preset": "obsidian_neon_dark",
                "props": {"headline": "ClipForge Studio", "screenshot_asset": "shot1.png"},
            },
            fx_style="tech-cyber-telemetry",
            fx_preset={},
            width=1920,
            height=1080,
            fps=30,
            duration_sec=3.5,
        )
        self.assertEqual(validate_scene_dsl(dsl.to_dict()), [])

        bad = dsl.to_dict()
        bad["stage_container"] = "invalid_container_xyz"
        bad["timing"]["duration_sec"] = -1.0
        bad["timing"]["width"] = 0
        errs = validate_scene_dsl(bad)
        self.assertGreaterEqual(len(errs), 3, f"应拦截非法容器/时长/尺寸，实际: {errs}")

    def test_02_default_dsl_never_triggers_experimental_tsx(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wf = Path(td)
            self.assertFalse(is_experimental_tsx_enabled(wf))
            out = try_generate_experimental_tsx(
                workspace_root=wf,
                workflow_root=wf,
                shot_id="S01",
                motion_spec={"stage_container": "glass_browser_3d"},
                studio_root=None,
            )
            self.assertIsNone(out)

    def test_03_motion_studio_cli_prebuilt_bundle_and_syntax(self) -> None:
        cli_mjs = Path(r"D:\soft\MotionStudio\cli.mjs")
        if not cli_mjs.is_file():
            self.skipTest("宿主机未安装 D:\\soft\\MotionStudio\\cli.mjs")
        src = cli_mjs.read_text(encoding="utf-8")
        self.assertIn("computePrebuiltSourceHash", src)
        self.assertIn(".prebuilt-bundle", src)
        self.assertIn("startLocalAssetServer", src)
        proc = subprocess.run(["node", "--check", str(cli_mjs)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_04_stage1_vision_all_failed_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            media_dir = ws / "media"
            media_dir.mkdir(parents=True)
            # 写入一个最小有效 PNG
            (media_dir / "demo.png").write_bytes(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x10\x00\x00\x00\x10\x08\x02\x00\x00\x00\x90wS\xde"
            )
            prod = ws / "production"
            prod.mkdir(parents=True)
            brief = prod / "brief.yaml"
            atomic_write_yaml(
                brief,
                {
                    "production": {"id": "p3-test"},
                    "media": {"input": str(media_dir), "output": str(ws / "out")},
                    "format": {"aspect_mode": "auto", "width": 1920, "height": 1080, "fps": 30},
                    "editing": {"skill": "product-launch-kinetic"},
                    "delivery": {"backend": "ffmpeg"},
                },
            )

            def _boom(_msgs, _attempt):
                raise RuntimeError("mock vision 503")

            ctx = self._make_ctx(ws, prod, options={"vision_mock_provider": _boom})
            with self.assertRaises(RuntimeError) as cm:
                handle_stage1_media_audit(ctx, {})
            self.assertIn("视觉识意门禁阻断", str(cm.exception))

    def test_05_stage4_5_degraded_placeholder_fail_closed_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            prod = ws / "production"
            prod.mkdir(parents=True)
            atomic_write_yaml(
                prod / "brief.yaml",
                {
                    "production": {"id": "p3-mg"},
                    "features": {"graphics": True},
                    "delivery": {"backend": "ffmpeg"},
                },
            )
            atomic_write_yaml(
                prod / "edit-blueprint.yaml",
                {
                    "version": 1,
                    "assembly_plan": {
                        "shots": [
                            {"shot_id": "S01", "beat_id": "B01", "shot_kind": "motion_graphic", "timeline_duration_sec": 3.0}
                        ]
                    },
                },
            )
            fake_res = MotionGraphicsPassResult(
                manifest_path=prod / "motion-graphics-manifest.json",
                sfx_cues_path=None,
                records=[
                    MotionShotRenderRecord(
                        shot_id="S01",
                        beat_id="B01",
                        clip_path=prod / "S01.mp4",
                        cache_key="abc",
                        cache_hit=False,
                        mode="degraded_placeholder",
                        duration_sec=3.0,
                        timeline_start_sec=0.0,
                        sfx_count=0,
                        degrade_reason="mock render timeout",
                    )
                ],
                cache_hits=0,
                rendered_count=1,
                degraded_count=1,
                external_cli_used=True,
                total_sfx_cues=0,
            )

            with mock.patch("engine.pipeline.stages.s04_5_motion_graphics.run_motion_graphics_pass", return_value=fake_res):
                ctx_block = self._make_ctx(ws, prod)
                with self.assertRaises(RuntimeError) as cm:
                    handle_stage4_5_motion_graphics(ctx_block, {})
                self.assertIn("Stage 4.5 质量门禁阻断", str(cm.exception))

                ctx_allow = self._make_ctx(ws, prod, options={"allow_degraded_fallback": True})
                res = handle_stage4_5_motion_graphics(ctx_allow, {})
                self.assertEqual(res.details["degraded_count"], 1)

    def test_06_stage7_and_stage9_fail_closed_gates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            prod = ws / "production"
            prod.mkdir(parents=True)
            atomic_write_yaml(prod / "brief.yaml", {"delivery": {"backend": "ffmpeg"}})
            atomic_write_yaml(prod / "edit-blueprint.yaml", {"version": 1})
            atomic_write_yaml(prod / "capability-resolution.yaml", {"version": 1})

            ctx = self._make_ctx(ws, prod)
            with self.assertRaises(FileNotFoundError):
                handle_stage7_prerender_qa(ctx, {})

            with self.assertRaises(FileNotFoundError) as cm9:
                handle_stage9_post_render_qa(ctx, {})
            self.assertIn("Fail-Closed", str(cm9.exception))

    def test_07_cli_serve_real_startup_and_health(self) -> None:
        """真实子进程拉起 `python cli.py serve`，验证桌面宿主启动链路与 /api/health。"""
        import json
        import socket
        import time
        import urllib.request

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        cli_py = WORKFLOW_ROOT / "cli.py"
        proc = subprocess.Popen(
            [sys.executable, str(cli_py), "serve", "--host", "127.0.0.1", "--port", str(port)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            health = None
            for _ in range(40):
                if proc.poll() is not None:
                    err = proc.stderr.read() if proc.stderr else ""
                    self.fail(f"cli.py serve 启动提前退出 (code={proc.returncode}): {err}")
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as resp:
                        health = json.loads(resp.read().decode("utf-8"))
                        break
                except Exception:
                    time.sleep(0.15)
            self.assertIsNotNone(health, "cli.py serve 未在预期时间内就绪 /api/health")
            self.assertTrue(health.get("ok"))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def test_08_stage8_and_stage9_same_run_dir_contract(self) -> None:
        """验证 Stage 8 写 run_dir/final-render-contract.json 且 Stage 9 从同一 run_dir 读取通过。"""
        from engine.pipeline.stages.s08_render import handle_stage8_render
        from engine.renderers.ffmpeg.binaries import RenderOutputResult
        from engine.storage.atomic_io import atomic_write_json

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            prod = ws / "production"
            run_dir = prod / "runs" / "run-20261217-test"
            run_dir.mkdir(parents=True)
            out_dir = ws / "output"
            out_dir.mkdir(parents=True)
            final_mp4 = out_dir / "demo_V1.mp4"
            final_mp4.write_bytes(b"\x00" * 2048)

            atomic_write_yaml(
                run_dir / "brief.snapshot.yaml",
                {
                    "production": {"id": "p3-run"},
                    "media": {"output": str(out_dir)},
                    "output": {"filename": "demo_V1.mp4"},
                    "delivery": {"backend": "ffmpeg"},
                },
            )
            atomic_write_json(run_dir / "assembly-report.json", {"video_timeline_path": str(run_dir / "v.mp4"), "expected_duration_sec": 4.0})
            atomic_write_json(run_dir / "finishing-report.json", {"mixed_audio_path": str(run_dir / "a.wav"), "has_real_audio": False})

            def _fake_render(**kwargs):
                cdir = kwargs["contract_dir"]
                cpath = cdir / "final-render-contract.json"
                atomic_write_json(cpath, {"final_artifact_path": str(final_mp4), "has_real_audio": False})
                return RenderOutputResult(
                    final_mp4_path=final_mp4,
                    clean_master_path=final_mp4,
                    contract_path=cpath,
                    ass_path=None,
                    has_subtitles=False,
                    has_real_audio=False,
                    expected_duration_sec=4.0,
                    width=1920,
                    height=1080,
                    fps=30.0,
                    ffprobe_summary={"video_codec": "h264", "width": 1920, "height": 1080, "duration_sec": 4.0},
                )

            ctx = PipelineContext(
                workspace_root=ws,
                workflow_root=WORKFLOW_ROOT,
                production_dir=prod,
                brief_path=run_dir / "brief.snapshot.yaml",
                state_path=run_dir / "pipeline-state.json",
                run_id="run-20261217-test",
                run_dir=run_dir,
                dry_run=False,
            )
            with mock.patch("engine.pipeline.stages.s08_render.render_standalone_mp4", side_effect=_fake_render):
                res8 = handle_stage8_render(ctx, {})
            self.assertTrue((run_dir / "final-render-contract.json").is_file())
            self.assertFalse((prod / "final-render-contract.json").is_file())
            self.assertEqual(res8.details["backend"], "ffmpeg")

            with (
                mock.patch("engine.pipeline.stages.s09_post_render_qa.summarize_ffprobe", return_value={"video_codec": "h264", "width": 1920, "height": 1080, "duration_sec": 4.0}),
                mock.patch("engine.pipeline.stages.s09_post_render_qa._locate_tool", return_value=None),
            ):
                res9 = handle_stage9_post_render_qa(ctx, {})
            self.assertEqual(res9.details["gate_verdict"], "PASS")
            self.assertTrue((run_dir / "final-artifact-gate-result.json").is_file())

    def test_09_motion_studio_dsl_serial_prepare_before_parallel(self) -> None:
        """验证 motion_studio_dsl 先串行执行 --prepare-only 热身，再进入并发镜头渲染。"""
        from engine.renderers.motion_studio_dsl import run_motion_graphics_pass
        from engine.renderers.registry import MotionStudioConfig

        call_order: list[str] = []

        def _fake_sub(cmd, **kwargs):
            if "--prepare-only" in cmd:
                call_order.append("PREPARE")
                return subprocess.CompletedProcess(cmd, 0, '{"ok":true}', "")
            out_path = Path(cmd[cmd.index("--out") + 1])
            call_order.append(f"SHOT:{out_path.stem}")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"\x00" * 2048)
            return subprocess.CompletedProcess(cmd, 0, "ok", "")

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            brief = {"format": {"width": 1920, "height": 1080, "fps": 30}, "features": {"graphics": True}}
            bp = {
                "assembly_plan": {
                    "shots": [
                        {"shot_id": "S01", "beat_id": "B01", "shot_kind": "motion_graphic", "timeline_duration_sec": 2.0, "motion_spec": {"stage_container": "glass_browser_3d", "camera_rig": "spring_dolly_in", "props": {"headline": "A"}}},
                        {"shot_id": "S02", "beat_id": "B02", "shot_kind": "motion_graphic", "timeline_duration_sec": 2.0, "motion_spec": {"stage_container": "kinetic_headline", "camera_rig": "whip_pan", "props": {"headline": "B"}}},
                    ]
                }
            }
            with (
                mock.patch("engine.renderers.motion_studio_dsl.try_generate_experimental_tsx", return_value=None),
                mock.patch("engine.renderers.motion_studio_dsl._run_subprocess", side_effect=_fake_sub),
                mock.patch("engine.renderers.motion_studio_dsl.summarize_ffprobe", return_value={"video_codec": "h264", "width": 1920, "height": 1080, "duration_sec": 2.0}),
            ):
                res = run_motion_graphics_pass(
                    workspace_root=ws,
                    workflow_root=WORKFLOW_ROOT,
                    brief=brief,
                    blueprint=bp,
                    dry_run=False,
                    studio_config=MotionStudioConfig(cli_command="node fake-cli.mjs", timeout_seconds=60),
                )
        self.assertEqual(len(res.records), 2)
        self.assertGreaterEqual(len(call_order), 3)
        self.assertEqual(call_order[0], "PREPARE", f"首次调用必须为 --prepare-only 热身，实际顺序: {call_order}")
        self.assertEqual(sorted(call_order[1:]), ["SHOT:S01", "SHOT:S02"])

    def test_10_tts_audio_subtitle_and_xfade_timeline_sync(self) -> None:
        """验证 narration.wav、canonical-subtitle-cues.json 与含 xfade 的 video_timeline.mp4 三轨对齐误差 <= 0.15s。"""
        from engine.renderers.ffmpeg.binaries import PreparedShot, resolve_media_binary, summarize_ffprobe
        from engine.renderers.ffmpeg.timeline import concat_video_timeline
        from engine.storage.atomic_io import safe_read_json
        from engine.tts_synthesizer import run_tts_and_timeline_align

        ff = resolve_media_binary("ffmpeg")
        if not ff:
            self.skipTest("宿主机未检测到 ffmpeg")

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            run_dir = ws / "production" / "runs" / "run-sync"
            run_dir.mkdir(parents=True)
            bp = {
                "version": 1,
                "beats": [
                    {"beat_id": "B01", "narration_text": "第一幕测试旁白节奏精准对齐"},
                    {"beat_id": "B02", "narration_text": "第二幕叠化转场零时长漂移"},
                ],
                "assembly_plan": {
                    "shots": [
                        {"shot_id": "S01", "beat_id": "B01", "shot_kind": "motion_graphic", "timeline_duration_sec": 2.0, "transition": "hard_cut"},
                        {"shot_id": "S02", "beat_id": "B02", "shot_kind": "motion_graphic", "timeline_duration_sec": 2.0, "transition": "cross_dissolve", "transition_duration_sec": 0.3},
                    ]
                },
            }
            with (
                mock.patch("engine.tts_synthesizer._synthesize_with_edge_tts", return_value=None),
                mock.patch("engine.tts_synthesizer._synthesize_with_windows_sapi", return_value=None),
            ):
                tts_res = run_tts_and_timeline_align(ws, brief={}, blueprint=bp, run_dir=run_dir)
            self.assertIsNotNone(tts_res)
            audio_dur = summarize_ffprobe(tts_res.narration_wav_path)["duration_sec"]
            cues_doc = safe_read_json(tts_res.canonical_cues_path, default={})
            cues = cues_doc.get("cues") or []
            self.assertEqual(len(cues), 2)
            self.assertLessEqual(abs(audio_dur - tts_res.total_duration_sec), 0.15)
            self.assertLessEqual(max(float(c["end"]) for c in cues), audio_dur + 0.05)

            # 按对齐后的镜头时长生成两段真实测试视频并以 xfade 叠化拼接
            aligned_shots = safe_read_json(run_dir / "canonical-subtitle-cues.json")
            import yaml
            aligned_bp = yaml.safe_load((run_dir / "timeline-aligned.yaml").read_text(encoding="utf-8"))
            shots_out = []
            for idx, sh in enumerate(aligned_bp["assembly_plan"]["shots"]):
                d = float(sh["timeline_duration_sec"])
                clip = run_dir / f"c{idx}.mp4"
                subprocess.run(
                    [ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=navy:s=320x180:r=30:d={d:.3f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
                    check=True,
                )
                shots_out.append(
                    PreparedShot(
                        index=idx,
                        shot_id=sh["shot_id"],
                        beat_id=sh["beat_id"],
                        shot_kind="motion_graphic",
                        clip_path=clip,
                        duration_sec=d,
                        transition_in="cross_dissolve" if idx == 1 else "hard_cut",
                        transition_duration_sec=0.3 if idx == 1 else 0.0,
                        motion_placeholder_used=False,
                    )
                )
            out_video = run_dir / "timeline.mp4"
            exp_dur = concat_video_timeline(shots_out, out_video, fps=30.0)
            video_dur = summarize_ffprobe(out_video)["duration_sec"]
            self.assertLessEqual(abs(video_dur - audio_dur), 0.15, f"视频({video_dur}s)与音频({audio_dur}s)偏差超 0.15s")
            self.assertLessEqual(abs(exp_dur - tts_res.total_duration_sec), 0.15)

    def test_11_2d_crisp_paradigms_registry_and_dsl(self) -> None:
        """验证 4 大 2D 锐利范式（diagram_canvas/collage_board/crisp_ui/comic_panel）注册与清晰度铁律。"""
        from engine.contracts.paradigm_registry import (
            build_paradigm_prompt_block,
            get_visual_paradigm,
            is_sharpness_protected_paradigm,
            list_visual_paradigms,
        )

        paradigms = list_visual_paradigms()
        ids = {p["paradigm_id"] for p in paradigms}
        for pid in ("diagram_canvas", "collage_board", "crisp_ui", "comic_panel"):
            self.assertIn(pid, ids)
            spec = get_visual_paradigm(pid)
            self.assertIsNotNone(spec)
            self.assertEqual(spec.render_pipeline, "2d_crisp")
            self.assertTrue(is_sharpness_protected_paradigm(pid))
            dsl = build_scene_dsl_from_shot(
                shot_id="S01",
                beat_id="B01",
                motion_spec={"stage_container": pid, "camera_rig": "spring_dolly_in", "props": {"headline": "测试"}},
                fx_style="tech-cyber-telemetry",
                fx_preset={},
                width=1920,
                height=1080,
                fps=30,
                duration_sec=3.0,
            )
            self.assertTrue(dsl.protect_sharpness)
            self.assertEqual(validate_scene_dsl(dsl.to_dict()), [])

        prompt_block = build_paradigm_prompt_block()
        self.assertIn("diagram_canvas", prompt_block)
        self.assertIn("collage_board", prompt_block)
        self.assertIn("comic_panel", prompt_block)


if __name__ == "__main__":
    unittest.main(verbosity=2)
