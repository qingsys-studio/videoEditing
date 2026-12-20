"""Phase A2 回归与架构验证单测：BeatDetector 毫秒级鼓点、TimingGrid 静音呼吸窗护栏、TTSManifest 强指纹与 content_locale。"""

from __future__ import annotations

from pathlib import Path
import math
import struct
import sys
import tempfile
import unittest
import wave

WF_ROOT = Path(__file__).resolve().parents[1] / "payload" / "video-workflow"
if str(WF_ROOT) not in sys.path:
    sys.path.insert(0, str(WF_ROOT))

from engine.audio.beat_detector import detect_beats_from_pcm_samples
from engine.audio.manifest import compute_text_sha256, save_tts_manifest, verify_tts_manifest
from engine.audio.providers import LocalVoiceUploadProvider, interpolate_word_timings
from engine.audio.timing_grid import build_timing_grid, load_timing_grid, save_timing_grid
from engine.contracts.audio_models import TTSManifest, resolve_default_voice_for_locale


def _write_dummy_wav(path: Path, duration_sec: float = 2.0, rate: int = 16000) -> None:
    n_frames = int(duration_sec * rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * n_frames)


class TestPhaseA2AudioAndTiming(unittest.TestCase):
    def test_beat_detector_120bpm_pure_python(self) -> None:
        # 构造 6 秒 1000Hz 低通信号：每 0.5 秒（120 BPM）触发一次强底鼓脉冲
        sr = 1000
        total_sec = 6.0
        samples = [0] * int(sr * total_sec)
        for k in range(1, 11):
            center = int(k * 0.5 * sr)
            for d in range(0, 45):
                if center + d < len(samples):
                    env = math.exp(-d / 12.0)
                    samples[center + d] = int(26000 * env * math.sin(2.0 * math.pi * 80.0 * d / sr))

        bpm, beats = detect_beats_from_pcm_samples(samples, sample_rate_hz=sr)
        self.assertGreaterEqual(len(beats), 7)
        self.assertTrue(110.0 <= bpm <= 130.0, f"期望 ~120 BPM，实际得到 {bpm}")

    def test_timing_grid_silence_window_guardrail(self) -> None:
        # 场景 A：第 1 段语音 2.65s 结束，第 2 段语音 3.45s 开始，存在充足静音呼吸窗 [2.70s, 3.40s]
        # 鼓点在 3.16s（距 raw_end 3.00s 为 0.16s <= 0.25s），应当精准磁吸！
        # 场景 B：第 2 段语音 5.98s 结束，第 3 段语音 6.02s 开始（紧凑口播无静音窗），
        # 即使鼓点在 5.90s（距 raw_end 6.00s 仅 0.10s），也严禁一刀切进尾音！
        segments = [
            {"cut_id": "S01", "beat_id": "B01", "raw_start_sec": 0.0, "raw_end_sec": 3.0, "speech_start_sec": 0.1, "speech_end_sec": 2.65},
            {"cut_id": "S02", "beat_id": "B02", "raw_start_sec": 3.0, "raw_end_sec": 6.0, "speech_start_sec": 3.45, "speech_end_sec": 5.98},
            {"cut_id": "S03", "beat_id": "B03", "raw_start_sec": 6.0, "raw_end_sec": 9.0, "speech_start_sec": 6.02, "speech_end_sec": 8.6},
        ]
        grid = build_timing_grid(segments, beat_timestamps=[3.16, 5.90], run_id="run_test_a2", fps=24.0)
        self.assertEqual(len(grid.anchors), 3)
        self.assertTrue(grid.anchors[0].snapped_to_beat)
        self.assertAlmostEqual(grid.anchors[0].end_sec, 3.1667, delta=0.05)
        self.assertFalse(grid.anchors[1].snapped_to_beat)
        self.assertGreaterEqual(grid.anchors[1].end_sec, 5.98)

        with tempfile.TemporaryDirectory() as td:
            p = save_timing_grid(Path(td), grid)
            self.assertTrue(p.is_file())
            loaded = load_timing_grid(Path(td))
            self.assertEqual(loaded["run_id"], "run_test_a2")

    def test_tts_manifest_fingerprint_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run_dir = Path(td)
            wav_p = run_dir / "narration.wav"
            _write_dummy_wav(wav_p, duration_sec=2.5)
            txt_hash = compute_text_sha256("欢迎使用 ClipForge Studio")
            save_tts_manifest(
                run_dir,
                TTSManifest(
                    run_id="run_001",
                    world_spec_sha256="spec_abc",
                    narration_text_sha256=txt_hash,
                    narration_wav_path=str(wav_p),
                    provider_id="edge_tts",
                    voice_id="zh-CN-YunxiNeural",
                    content_locale="zh-CN",
                    total_speech_sec=2.5,
                ),
            )
            ok, _ = verify_tts_manifest(
                run_dir,
                expected_run_id="run_001",
                expected_spec_sha256="spec_abc",
                expected_text_sha256=txt_hash,
            )
            self.assertTrue(ok)

            # 文本修改后必须 Fail-Closed 拒绝复用旧音频
            bad_ok, reason = verify_tts_manifest(
                run_dir,
                expected_run_id="run_001",
                expected_spec_sha256="spec_abc",
                expected_text_sha256=compute_text_sha256("修改后的新台词"),
            )
            self.assertFalse(bad_ok)
            self.assertIn("narration_text_sha256", reason)

    def test_local_voice_interpolation_and_content_locale_voices(self) -> None:
        self.assertEqual(resolve_default_voice_for_locale("en-US"), "en-US-AndrewMultilingualNeural")
        self.assertEqual(resolve_default_voice_for_locale("zh-CN"), "zh-CN-YunxiNeural")
        self.assertEqual(resolve_default_voice_for_locale("en-US", "zh-CN-YunxiNeural"), "en-US-AndrewMultilingualNeural")

        en_words = interpolate_word_timings("Speak to direct cinema videos", 0.0, 2.5)
        self.assertEqual([w.text for w in en_words], ["Speak", "to", "direct", "cinema", "videos"])
        self.assertAlmostEqual(en_words[-1].end_sec, 2.5, places=3)

        with tempfile.TemporaryDirectory() as td:
            src_wav = Path(td) / "human.wav"
            out_wav = Path(td) / "copied.wav"
            _write_dummy_wav(src_wav, duration_sec=3.0)
            provider = LocalVoiceUploadProvider(src_wav)
            res = provider.synthesize(text="改一笔立刻成型", out_wav=out_wav, content_locale="zh-CN")
            self.assertAlmostEqual(res.duration_sec, 3.0, places=2)
            self.assertEqual(res.timing_source, "interpolated")
            self.assertEqual(len(res.word_timings), 7)


if __name__ == "__main__":
    unittest.main()
