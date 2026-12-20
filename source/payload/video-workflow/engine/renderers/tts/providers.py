"""路线 3 扩展底座：可插拔拟人配音提供者协议（BaseVoiceProvider）。

内置：
1. EdgeTTSProvider（免费默认保底）
2. LocalAudioProvider（真人干声 / 本地配音文件）
3. ExternalApiTTSProvider（标准 OpenAI / Fish Audio / MiniMax / 豆包 / CosyVoice 扩展位）
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import urllib.request


@dataclass(frozen=True)
class VoiceSynthesisResult:
    ok: bool
    provider: str
    output_path: Optional[Path]
    error: str = ""


class BaseVoiceProvider(ABC):
    """统一配音合成插件协议。"""

    provider_id: str = "base"
    display_name: str = "Base Voice Provider"

    @abstractmethod
    def is_available(self, config: Dict[str, Any]) -> bool:
        """当前配置与运行环境是否就绪。"""

    @abstractmethod
    def synthesize(self, text: str, out_path: Path, voice_id: str, config: Dict[str, Any]) -> VoiceSynthesisResult:
        """将文本合成为音频文件写入 out_path。"""


class EdgeTTSProvider(BaseVoiceProvider):
    provider_id = "edge_tts"
    display_name = "Edge-TTS（内置免费）"

    def is_available(self, config: Dict[str, Any]) -> bool:
        return True

    def synthesize(self, text: str, out_path: Path, voice_id: str, config: Dict[str, Any]) -> VoiceSynthesisResult:
        from engine.tts_synthesizer import _synthesize_single_beat

        try:
            _synthesize_single_beat(text, out_path, voice_id or "zh-CN-YunxiNeural")
            return VoiceSynthesisResult(ok=out_path.is_file(), provider=self.provider_id, output_path=out_path)
        except Exception as exc:  # noqa: BLE001
            return VoiceSynthesisResult(ok=False, provider=self.provider_id, output_path=None, error=str(exc))


class ExternalApiTTSProvider(BaseVoiceProvider):
    """标准外部拟人 TTS 扩展位（兼容 OpenAI `/audio/speech`、Fish Audio、MiniMax、本地 CosyVoice）。"""

    provider_id = "external_api_tts"
    display_name = "商业拟人语音 API（Fish / MiniMax / CosyVoice）"

    def is_available(self, config: Dict[str, Any]) -> bool:
        return bool(str(config.get("tts_api_base_url") or "").strip())

    def synthesize(self, text: str, out_path: Path, voice_id: str, config: Dict[str, Any]) -> VoiceSynthesisResult:
        base_url = str(config.get("tts_api_base_url") or "").strip().rstrip("/")
        api_key = str(config.get("tts_api_key") or "").strip()
        model = str(config.get("tts_api_model") or "tts-1").strip()
        if not base_url:
            return VoiceSynthesisResult(ok=False, provider=self.provider_id, output_path=None, error="未配置 tts_api_base_url")

        endpoint = base_url if base_url.endswith("/speech") else f"{base_url}/audio/speech"
        body = json.dumps({"model": model, "input": text, "voice": voice_id or "alloy", "response_format": "wav"}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(raw)
            return VoiceSynthesisResult(ok=True, provider=self.provider_id, output_path=out_path)
        except Exception as exc:  # noqa: BLE001
            return VoiceSynthesisResult(ok=False, provider=self.provider_id, output_path=None, error=str(exc))


_PROVIDERS: Dict[str, BaseVoiceProvider] = {
    "edge_tts": EdgeTTSProvider(),
    "external_api_tts": ExternalApiTTSProvider(),
}


def list_voice_providers(config: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    cfg = config or {}
    return [
        {
            "provider_id": p.provider_id,
            "display_name": p.display_name,
            "available": p.is_available(cfg),
        }
        for p in _PROVIDERS.values()
    ]


def resolve_voice_provider(config: Optional[Dict[str, Any]] = None) -> BaseVoiceProvider:
    """按配置优先级解析可用配音提供者（配置了外部拟人 TTS API 时优先使用，否则回退 Edge-TTS）。"""
    cfg = config or {}
    preferred = str(cfg.get("tts_provider") or "").strip()
    if preferred and preferred in _PROVIDERS and _PROVIDERS[preferred].is_available(cfg):
        return _PROVIDERS[preferred]
    if _PROVIDERS["external_api_tts"].is_available(cfg):
        return _PROVIDERS["external_api_tts"]
    return _PROVIDERS["edge_tts"]
