"""L0 纯契约：统一音频供应商、TTS 指纹清单、鼓点序列与单一时间基准 TimingGrid（零外部依赖）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


TIMING_GRID_SCHEMA_VERSION = "2.0"

CONTENT_LOCALE_DEFAULT_VOICES: Dict[str, str] = {
    "zh-CN": "zh-CN-YunxiNeural",
    "en-US": "en-US-AndrewMultilingualNeural",
}


def resolve_default_voice_for_locale(content_locale: str, preferred_voice: str = "") -> str:
    """根据成片语言 content_locale 自动匹配默认神经语音音色（允许用户显式覆盖）。"""
    loc = str(content_locale or "auto").strip()
    pref = str(preferred_voice or "").strip()
    if loc == "en-US":
        if pref and pref.lower().startswith("en-"):
            return pref
        return CONTENT_LOCALE_DEFAULT_VOICES["en-US"]
    if loc == "zh-CN":
        if pref and pref.lower().startswith("zh-"):
            return pref
        return CONTENT_LOCALE_DEFAULT_VOICES["zh-CN"]
    return pref or CONTENT_LOCALE_DEFAULT_VOICES["zh-CN"]


@dataclass
class WordTiming:
    """词/短语级时间戳（对无原生时间戳的供应商为可选降级插值生成）。"""

    text: str
    start_sec: float
    end_sec: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "start_sec": round(self.start_sec, 4),
            "end_sec": round(self.end_sec, 4),
        }


@dataclass
class TTSSynthesisResult:
    """统一 TTS 合成回执契约。"""

    wav_path: str
    duration_sec: float
    provider_id: str
    voice_id: str
    word_timings: List[WordTiming] = field(default_factory=list)
    timing_source: str = "interpolated"  # native | interpolated

    def to_dict(self) -> Dict[str, Any]:
        return {
            "wav_path": self.wav_path,
            "duration_sec": round(self.duration_sec, 4),
            "provider_id": self.provider_id,
            "voice_id": self.voice_id,
            "timing_source": self.timing_source,
            "word_timings": [w.to_dict() for w in self.word_timings],
        }


@dataclass
class TTSManifest:
    """强指纹绑定清单（tts-manifest.json）：彻底杜绝跨 Run 读取旧音频。"""

    run_id: str
    world_spec_sha256: str
    narration_text_sha256: str
    narration_wav_path: str
    provider_id: str
    voice_id: str
    content_locale: str = "auto"
    total_speech_sec: float = 0.0
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BeatTrackInfo:
    """BGM 轻量低频能量包络提取的鼓点序列。"""

    source_audio: str
    bpm: float = 0.0
    sample_rate_hz: int = 1000
    beat_timestamps: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_audio": self.source_audio,
            "bpm": round(self.bpm, 2),
            "sample_rate_hz": self.sample_rate_hz,
            "beat_timestamps": [round(t, 4) for t in self.beat_timestamps],
        }


@dataclass
class TimingGridAnchor:
    """单个镜头/分幕在单一时间基准上的权威起止点。"""

    cut_id: str
    beat_id: str
    start_sec: float
    end_sec: float
    speech_start_sec: float
    speech_end_sec: float
    snapped_to_beat: bool = False
    snapped_beat_sec: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cut_id": self.cut_id,
            "beat_id": self.beat_id,
            "start_sec": round(self.start_sec, 4),
            "end_sec": round(self.end_sec, 4),
            "speech_start_sec": round(self.speech_start_sec, 4),
            "speech_end_sec": round(self.speech_end_sec, 4),
            "snapped_to_beat": self.snapped_to_beat,
            "snapped_beat_sec": round(self.snapped_beat_sec, 4) if self.snapped_beat_sec is not None else None,
        }


@dataclass
class TimingGrid:
    """唯一时间基准契约（timing-grid.json）：供字幕、切镜、转场与音效统一消费。"""

    run_id: str
    fps: float
    total_duration_sec: float
    anchors: List[TimingGridAnchor] = field(default_factory=list)
    beat_timestamps: List[float] = field(default_factory=list)
    schema_version: str = TIMING_GRID_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "fps": round(self.fps, 3),
            "total_duration_sec": round(self.total_duration_sec, 4),
            "anchors": [a.to_dict() for a in self.anchors],
            "beat_timestamps": [round(t, 4) for t in self.beat_timestamps],
        }
