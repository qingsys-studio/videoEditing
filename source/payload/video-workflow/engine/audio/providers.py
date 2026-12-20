"""L2 音频层：统一 TTS 插件接口（BaseTTSProvider）、真人干声适配器、BYOK 高情感 HTTP 适配器与可选词级插值。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import re
import shutil
import urllib.request
import wave

from engine.contracts.audio_models import (
    TTSSynthesisResult,
    WordTiming,
    resolve_default_voice_for_locale,
)


def _tokenize_for_timing(text: str) -> List[str]:
    """同时兼容中文逐字/短语与英文按词切分，剔除纯标点。"""
    tokens = re.findall(r"[A-Za-z0-9']+|[一-龥]", str(text or ""))
    return [t for t in tokens if t.strip()]


def interpolate_word_timings(
    text: str,
    speech_start_sec: float,
    speech_end_sec: float,
) -> List[WordTiming]:
    """当真人干声或外部 BYOK TTS 未返回词级时间戳时，按字符权重在语音区间内精准插值对齐。"""
    tokens = _tokenize_for_timing(text)
    dur = max(0.05, float(speech_end_sec) - float(speech_start_sec))
    if not tokens:
        return []
    weights = [max(1.0, len(tok) * 0.45 if tok.isascii() else 1.0) for tok in tokens]
    total_w = sum(weights) or 1.0
    cursor = float(speech_start_sec)
    out: List[WordTiming] = []
    for tok, w in zip(tokens, weights):
        seg_dur = dur * (w / total_w)
        out.append(WordTiming(text=tok, start_sec=cursor, end_sec=cursor + seg_dur))
        cursor += seg_dur
    if out:
        out[-1].end_sec = float(speech_end_sec)
    return out


def probe_wav_duration_sec(wav_path: Path) -> float:
    """零依赖读取标准 PCM WAV 时长（秒）。"""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return float(frames) / float(rate)
    except Exception:  # noqa: BLE001
        pass
    return 0.0


class BaseTTSProvider(ABC):
    """统一语音供应商抽象接口（支持内置免费保底、真人干声与 BYOK 高情感 API）。"""

    provider_id: str = "base"

    @abstractmethod
    def synthesize(
        self,
        *,
        text: str,
        out_wav: Path,
        content_locale: str = "auto",
        voice_id: str = "",
        rate: str = "+0%",
    ) -> TTSSynthesisResult:
        raise NotImplementedError


class LocalVoiceUploadProvider(BaseTTSProvider):
    """真人干声上传适配器：复用本地音频并用字符权重插值生成可选词级时间戳。"""

    provider_id = "local_human_voice"

    def __init__(self, source_audio: Path) -> None:
        self.source_audio = Path(source_audio).resolve()

    def synthesize(
        self,
        *,
        text: str,
        out_wav: Path,
        content_locale: str = "auto",
        voice_id: str = "human_upload",
        rate: str = "+0%",
    ) -> TTSSynthesisResult:
        if not self.source_audio.is_file():
            raise FileNotFoundError(f"真人配音文件不存在: {self.source_audio}")
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        if self.source_audio != out_wav.resolve():
            shutil.copy2(self.source_audio, out_wav)
        dur = probe_wav_duration_sec(out_wav)
        if dur <= 0.0:
            dur = max(1.0, len(_tokenize_for_timing(text)) * 0.28)
        timings = interpolate_word_timings(text, 0.0, dur)
        return TTSSynthesisResult(
            wav_path=str(out_wav),
            duration_sec=dur,
            provider_id=self.provider_id,
            voice_id=voice_id or "human_upload",
            word_timings=timings,
            timing_source="interpolated",
        )


class ByokHttpTTSProvider(BaseTTSProvider):
    """标准 BYOK 高情感 HTTP 语音插件（兼容 OpenAI Audio / FishAudio / CosyVoice / 豆包网关）。"""

    provider_id = "byok_http_tts"

    def __init__(
        self,
        *,
        endpoint_url: str,
        api_key: str,
        model: str = "tts-1",
        timeout_sec: float = 45.0,
    ) -> None:
        self.endpoint_url = endpoint_url.strip()
        self.api_key = api_key.strip()
        self.model = model.strip() or "tts-1"
        self.timeout_sec = float(timeout_sec)

    def synthesize(
        self,
        *,
        text: str,
        out_wav: Path,
        content_locale: str = "auto",
        voice_id: str = "",
        rate: str = "+0%",
    ) -> TTSSynthesisResult:
        eff_voice = resolve_default_voice_for_locale(content_locale, voice_id)
        payload: Dict[str, Any] = {
            "model": self.model,
            "input": text,
            "voice": eff_voice,
            "response_format": "wav",
        }
        req = urllib.request.Request(
            url=self.endpoint_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            audio_bytes = resp.read()
        out_wav.write_bytes(audio_bytes)
        dur = probe_wav_duration_sec(out_wav)
        if dur <= 0.0:
            dur = max(1.0, len(_tokenize_for_timing(text)) * 0.25)
        timings = interpolate_word_timings(text, 0.0, dur)
        return TTSSynthesisResult(
            wav_path=str(out_wav),
            duration_sec=dur,
            provider_id=self.provider_id,
            voice_id=eff_voice,
            word_timings=timings,
            timing_source="interpolated",
        )
