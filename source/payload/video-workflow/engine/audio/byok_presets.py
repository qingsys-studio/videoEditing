"""L2 音频层：高情感 BYOK TTS 供应商预设与插件工厂（FishAudio / 豆包语音 / CosyVoice / 内置保底）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from engine.audio.providers import BaseTTSProvider, ByokHttpTTSProvider, LocalVoiceUploadProvider


@dataclass(frozen=True)
class ByokTTSPreset:
    """外部高情感语音供应商标准协议模板。"""

    provider_id: str
    label_zh: str
    label_en: str
    default_api_url: str
    default_voice_id: str
    requires_api_key: bool = True
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


BYOK_TTS_PRESETS: Dict[str, ByokTTSPreset] = {
    "edge_tts": ByokTTSPreset(
        provider_id="edge_tts",
        label_zh="Edge-TTS（免费内置保底）",
        label_en="Edge-TTS (Built-in Free)",
        default_api_url="",
        default_voice_id="zh-CN-YunxiNeural",
        requires_api_key=False,
        notes="零配置免 Key 默认可用，支持中英文多音色与原生词级边界时间戳。",
    ),
    "fish_audio": ByokTTSPreset(
        provider_id="fish_audio",
        label_zh="FishAudio（高情感拟真 · BYOK）",
        label_en="FishAudio (Expressive BYOK)",
        default_api_url="https://api.fish.audio/v1/tts",
        default_voice_id="default",
        requires_api_key=True,
        notes="高拟真呼吸停顿与情绪张力，兼容标准 Bearer Token 接口。",
    ),
    "doubao_tts": ByokTTSPreset(
        provider_id="doubao_tts",
        label_zh="豆包语音 · 火山引擎（中文口播高情感 · BYOK）",
        label_en="Doubao / Volcengine TTS (BYOK)",
        default_api_url="https://openspeech.bytedance.com/api/v1/tts",
        default_voice_id="BV700_V2_streaming",
        requires_api_key=True,
        notes="中文商业解说与短视频口播自然度极高，需填入自定义网关或 Token。",
    ),
    "cosyvoice": ByokTTSPreset(
        provider_id="cosyvoice",
        label_zh="CosyVoice（通义/自部署音色克隆 · BYOK）",
        label_en="CosyVoice (Cloud / Self-Hosted BYOK)",
        default_api_url="http://127.0.0.1:9880/v1/audio/speech",
        default_voice_id="longxiaochun",
        requires_api_key=False,
        notes="支持云端 DashScope 或本地自部署开源高情感音色克隆服务。",
    ),
}


def list_byok_tts_presets() -> List[Dict[str, Any]]:
    return [p.to_dict() for p in BYOK_TTS_PRESETS.values()]


def normalize_tts_byok_config(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    pid = str(data.get("provider") or "edge_tts").strip()
    if pid not in BYOK_TTS_PRESETS:
        pid = "edge_tts"
    preset = BYOK_TTS_PRESETS[pid]
    return {
        "provider": pid,
        "api_url": str(data.get("api_url") or preset.default_api_url).strip(),
        "api_key": str(data.get("api_key") or "").strip(),
        "voice_id": str(data.get("voice_id") or preset.default_voice_id).strip(),
        "timeout_seconds": max(10, int(data.get("timeout_seconds") or 60)),
    }


def create_byok_tts_provider(config: Optional[Dict[str, Any]]) -> Optional[BaseTTSProvider]:
    """根据 studio-settings.yaml 的 tts_byok 配置实例化对应插件；edge_tts 返回 None 走内置合成器。"""
    norm = normalize_tts_byok_config(config)
    pid = norm["provider"]
    if pid == "edge_tts":
        return None
    if pid == "local_upload":
        return LocalVoiceUploadProvider()
    if not norm["api_url"]:
        return None
    provider = ByokHttpTTSProvider(
        endpoint_url=norm["api_url"],
        api_key=norm["api_key"],
        timeout_sec=float(norm["timeout_seconds"]),
    )
    provider.provider_id = pid
    return provider
