#!/usr/bin/env python3
"""里程碑 2 验收测试：6 套动效字幕皮肤、词级切片、内置/本地曲库与配音库、真人干声上传 API。"""

from __future__ import annotations

from pathlib import Path
import base64
import json
import sys
import tempfile
import threading
import unittest
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow"
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.contracts.subtitle_styles import list_subtitle_styles, resolve_subtitle_style_for_paradigm
from engine.renderers.subtitle_slicer import build_shot_subtitle_overlay
from engine.server import create_studio_server
from engine.skills.music_library import ensure_builtin_music_library, list_all_music_tracks
from engine.storage.atomic_io import atomic_write_yaml
from engine.tts_synthesizer import _build_word_timings


class TestMilestone2AudioSubtitles(unittest.TestCase):
    def test_01_subtitle_styles_and_word_slicing(self) -> None:
        styles = list_subtitle_styles()
        self.assertGreaterEqual(len(styles), 6)
        self.assertEqual(resolve_subtitle_style_for_paradigm("comic_panel", "auto"), "comic_impact")
        self.assertEqual(resolve_subtitle_style_for_paradigm("diagram_canvas", "auto"), "paper_minimal")
        self.assertEqual(resolve_subtitle_style_for_paradigm("crisp_ui", "auto"), "glass_pill")

        words = _build_word_timings("ClipForge 让创作更简单", 1.0, 3.0)
        self.assertGreaterEqual(len(words), 6)
        self.assertAlmostEqual(words[0]["start"], 1.0, places=2)
        self.assertAlmostEqual(words[-1]["end"], 3.0, places=2)

        overlay = build_shot_subtitle_overlay(
            all_cues=[{"text": "ClipForge 让创作更简单", "start": 1.0, "end": 3.0, "words": words}],
            shot_start_sec=0.5,
            shot_duration_sec=3.0,
            stage_container="comic_panel",
            requested_style="auto",
        )
        self.assertTrue(overlay["enabled"])
        self.assertEqual(overlay["style_id"], "comic_impact")
        self.assertEqual(len(overlay["cues"]), 1)
        self.assertAlmostEqual(overlay["cues"][0]["start"], 0.5, places=2)

    def test_02_builtin_music_library_and_local_scan(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wf = Path(td) / "wf"
            tracks = ensure_builtin_music_library(wf)
            self.assertEqual(len(tracks), 4)
            for t in tracks:
                p = Path(t.file_path)
                self.assertTrue(p.is_file())
                self.assertGreater(p.stat().st_size, 50_000)

            all_tracks = list_all_music_tracks(wf)
            self.assertEqual(len(all_tracks), 4)

    def test_03_assets_library_and_upload_http_api(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            prod = ws / "video-workflow" / "production"
            prod.mkdir(parents=True)
            atomic_write_yaml(prod / "brief.yaml", {"production": {"id": "m2"}, "delivery": {"backend": "ffmpeg"}})
            local_music = root / "my_music"
            local_music.mkdir()
            (local_music / "custom_chill.mp3").write_bytes(b"ID3" + b"\x00" * 2048)

            server, _ctx = create_studio_server(workflow_root=WORKFLOW_ROOT, default_workspace=ws, port=0)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/api/assets/library", timeout=5) as resp:
                    lib = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(lib["subtitle_styles"]), 6)
                self.assertGreaterEqual(len(lib["music_tracks"]), 4)
                self.assertGreaterEqual(len(lib["voice_presets"]), 4)

                # 上传真人干声与自定义 BGM
                dummy_b64 = base64.b64encode(b"RIFF" + b"\x00" * 1024).decode("ascii")
                req_v = urllib.request.Request(
                    f"{base}/api/assets/upload-voice",
                    data=json.dumps({"filename": "my_human_voice.wav", "content_base64": dummy_b64}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_v, timeout=5) as resp:
                    rv = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(rv["ok"])
                self.assertTrue(Path(rv["file_path"]).is_file())

                req_b = urllib.request.Request(
                    f"{base}/api/assets/upload-bgm",
                    data=json.dumps({"filename": "my_bgm.mp3", "content_base64": dummy_b64}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_b, timeout=5) as resp:
                    rb = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(rb["ok"])
                self.assertTrue(Path(rb["file_path"]).is_file())
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
