"""LLM 配置加载、模型数据契约、思考链清洗与离线 Mock 构造器。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import json
import os
import re

from engine.storage.atomic_io import safe_read_yaml


DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_TIMEOUT_SECONDS = 60
THINKING_TIMEOUT_SECONDS = 180
DEFAULT_MAX_RETRIES = 2
VALID_REASONING_EFFORTS = ("auto", "low", "medium", "high")
VALID_THINKING_PROTOCOLS = ("auto", "openai", "deepseek_extra")


class LLMAdapterError(Exception):
    """LLM 适配器基础异常。"""


class LLMConfigError(LLMAdapterError):
    """缺少必要配置（如未设置 API Key 且未启用离线 Mock）。"""


class LLMRequestError(LLMAdapterError):
    """HTTP 传输、超时或响应解析错误。"""


class LLMValidationExhaustedError(LLMAdapterError):
    """超过最大重试次数后输出仍未通过确定性校验（触发 Fail Closed）。"""

    def __init__(
        self,
        message: str,
        errors: Sequence[str],
        attempts: int,
        last_raw_text: str = "",
    ) -> None:
        super().__init__(message)
        self.errors = list(errors)
        self.attempts = attempts
        self.last_raw_text = last_raw_text


@dataclass(frozen=True)
class LLMConfig:
    """已解析的 LLM 运行配置。"""

    api_key: str
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    vision_model: str = ""
    vision_base_url: str = ""
    vision_api_key: str = ""
    temperature: float = DEFAULT_TEMPERATURE
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    enable_thinking: bool = False
    reasoning_effort: str = "medium"
    thinking_protocol: str = "auto"
    source: str = "default"


@dataclass
class LLMGenerationResult:
    """带校验结果的结构化生成返回值。"""

    parsed: Any
    raw_text: str
    model: str
    attempts: int
    retries: int
    used_mock: bool
    reasoning_text: str = ""


MockResponseProvider = Callable[[List[Dict[str, str]], int], str]
ValidationCallback = Callable[[str], Tuple[Any, List[str]]]


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("true", "1", "yes", "on", "enabled"):
        return True
    if text in ("false", "0", "no", "off", "disabled"):
        return False
    return default


def extract_reasoning_and_clean_content(
    content: str,
    reasoning_content: Optional[str] = None,
) -> Tuple[str, str]:
    """统一提取 message.reasoning_content 与正文中的 <think>...</think> 区块，并清洗主文本。"""
    reasoning_parts: List[str] = []
    if isinstance(reasoning_content, str) and reasoning_content.strip():
        reasoning_parts.append(reasoning_content.strip())

    raw = content or ""
    think_matches = re.findall(r"<think>(.*?)</think>", raw, flags=re.IGNORECASE | re.DOTALL)
    for chunk in think_matches:
        if chunk.strip():
            reasoning_parts.append(chunk.strip())

    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
    if "<think>" in cleaned.lower():
        cleaned = re.sub(r"</?think>", "", cleaned, flags=re.IGNORECASE).strip()

    reasoning_text = "\n\n".join(reasoning_parts).strip()
    return cleaned, reasoning_text


def load_llm_config(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
    env: Optional[Dict[str, str]] = None,
) -> LLMConfig:
    """按优先级加载 LLM 配置：环境变量 > 工作区 runtime/llm-config.yaml > 全局 runtime/llm-config.yaml。"""
    environ = env if env is not None else os.environ
    wf = Path(workflow_root).resolve() if workflow_root is not None else Path(__file__).resolve().parents[2]

    merged: Dict[str, Any] = {
        "api_key": "",
        "base_url": DEFAULT_BASE_URL,
        "model": DEFAULT_MODEL,
        "vision_model": "",
        "vision_base_url": "",
        "vision_api_key": "",
        "temperature": DEFAULT_TEMPERATURE,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "max_retries": DEFAULT_MAX_RETRIES,
        "enable_thinking": False,
        "reasoning_effort": "medium",
        "thinking_protocol": "auto",
    }
    sources: List[str] = []

    global_cfg_path = wf / "runtime" / "llm-config.yaml"
    if global_cfg_path.is_file():
        global_cfg = safe_read_yaml(global_cfg_path, default={})
        if isinstance(global_cfg, dict):
            for k in merged:
                if k in global_cfg and global_cfg[k] is not None and global_cfg[k] != "":
                    merged[k] = global_cfg[k]
            sources.append(f"global:{global_cfg_path}")

    if workspace_root is not None:
        ws_cfg_path = Path(workspace_root).resolve() / "video-workflow" / "runtime" / "llm-config.yaml"
        if ws_cfg_path.is_file() and ws_cfg_path != global_cfg_path:
            ws_cfg = safe_read_yaml(ws_cfg_path, default={})
            if isinstance(ws_cfg, dict):
                for k in merged:
                    if k in ws_cfg and ws_cfg[k] is not None and ws_cfg[k] != "":
                        merged[k] = ws_cfg[k]
                sources.append(f"workspace:{ws_cfg_path}")

    env_map = {
        "api_key": "VEW_LLM_API_KEY",
        "base_url": "VEW_LLM_BASE_URL",
        "model": "VEW_LLM_MODEL",
        "vision_model": "VEW_VISION_MODEL",
        "vision_base_url": "VEW_VISION_BASE_URL",
        "vision_api_key": "VEW_VISION_API_KEY",
        "temperature": "VEW_LLM_TEMPERATURE",
        "timeout_seconds": "VEW_LLM_TIMEOUT_SECONDS",
        "max_retries": "VEW_LLM_MAX_RETRIES",
        "enable_thinking": "VEW_LLM_ENABLE_THINKING",
        "reasoning_effort": "VEW_LLM_REASONING_EFFORT",
        "thinking_protocol": "VEW_LLM_THINKING_PROTOCOL",
    }
    env_used = False
    for key, env_name in env_map.items():
        val = environ.get(env_name)
        if val is not None and str(val).strip() != "":
            merged[key] = str(val).strip()
            env_used = True
    if env_used:
        sources.append("env")

    effort = str(merged["reasoning_effort"]).strip().lower()
    if effort not in VALID_REASONING_EFFORTS:
        effort = "medium"
    protocol = str(merged["thinking_protocol"]).strip().lower()
    if protocol not in VALID_THINKING_PROTOCOLS:
        protocol = "auto"

    return LLMConfig(
        api_key=str(merged["api_key"]).strip(),
        base_url=str(merged["base_url"]).strip().rstrip("/"),
        model=str(merged["model"]).strip(),
        vision_model=str(merged["vision_model"]).strip(),
        vision_base_url=str(merged["vision_base_url"]).strip().rstrip("/"),
        vision_api_key=str(merged["vision_api_key"]).strip(),
        temperature=float(merged["temperature"]),
        timeout_seconds=int(merged["timeout_seconds"]),
        max_retries=int(merged["max_retries"]),
        enable_thinking=_parse_bool(merged["enable_thinking"], default=False),
        reasoning_effort=effort,
        thinking_protocol=protocol,
        source=",".join(sources) if sources else "default",
    )


def _build_mock_provider_from_file(mock_file: Path) -> MockResponseProvider:
    if not mock_file.is_file():
        raise LLMConfigError(f"VEW_LLM_MOCK_FILE 指向的文件不存在: {mock_file}")
    raw = mock_file.read_text(encoding="utf-8")

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = None

    if isinstance(parsed, list) and parsed:
        responses = [
            item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
            for item in parsed
        ]

        def _seq_provider(_messages: List[Dict[str, str]], attempt: int) -> str:
            idx = min(attempt, len(responses) - 1)
            return responses[idx]

        return _seq_provider

    if isinstance(parsed, dict):
        if "choices" in parsed and isinstance(parsed["choices"], list) and parsed["choices"]:
            content = str((parsed["choices"][0].get("message") or {}).get("content") or "")
        elif "content" in parsed:
            content = str(parsed["content"])
        else:
            content = raw

        def _dict_provider(_messages: List[Dict[str, str]], _attempt: int) -> str:
            return content

        return _dict_provider

    def _text_provider(_messages: List[Dict[str, str]], _attempt: int) -> str:
        return raw

    return _text_provider
