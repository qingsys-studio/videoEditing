"""定点 LLM 认知适配器（OpenAI 兼容 /chat/completions）。

仅使用 Python 3.12 标准库（urllib.request / json / os / re）与 PyYAML，不引入任何额外第三方依赖。
支持：
- 配置优先级：环境变量 > 工作区 runtime/llm-config.yaml > 全局 runtime/llm-config.yaml
- 深度思考开关 (enable_thinking)、推理等级 (reasoning_effort) 与协议适配 (thinking_protocol)
- HTTP 400 不兼容推理扩展参数自动降级重试一次
- 统一提取 reasoning_content 与 <think>...</think> 思考链，并清洗主输出文本保证结构化解析 100% 稳定
- 离线确定性 Mock：支持构造函数注入 mock_response_provider 或环境变量 VEW_LLM_MOCK_FILE
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import base64
import json
import logging
import os
import re
import urllib.error
import urllib.request

import yaml


logger = logging.getLogger(__name__)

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


def _load_yaml_optional(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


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
    # 兜底：若存在未闭合的 <think> 标签则截断或清理标签头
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
    wf = Path(workflow_root).resolve() if workflow_root is not None else Path(__file__).resolve().parent.parent

    merged: Dict[str, Any] = {
        "api_key": "",
        "base_url": DEFAULT_BASE_URL,
        "model": DEFAULT_MODEL,
        "vision_model": "",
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
        global_cfg = _load_yaml_optional(global_cfg_path)
        for k in merged:
            if k in global_cfg and global_cfg[k] is not None and global_cfg[k] != "":
                merged[k] = global_cfg[k]
        sources.append(f"global:{global_cfg_path}")

    if workspace_root is not None:
        ws_cfg_path = Path(workspace_root).resolve() / "video-workflow" / "runtime" / "llm-config.yaml"
        if ws_cfg_path.is_file() and ws_cfg_path != global_cfg_path:
            ws_cfg = _load_yaml_optional(ws_cfg_path)
            for k in merged:
                if k in ws_cfg and ws_cfg[k] is not None and ws_cfg[k] != "":
                    merged[k] = ws_cfg[k]
            sources.append(f"workspace:{ws_cfg_path}")

    env_map = {
        "api_key": "VEW_LLM_API_KEY",
        "base_url": "VEW_LLM_BASE_URL",
        "model": "VEW_LLM_MODEL",
        "vision_model": "VEW_VISION_MODEL",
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


class OpenAICompatibleAdapter:
    """标准 OpenAI 兼容 /chat/completions 轻量适配器（支持深度思考与自动降级）。"""

    def __init__(
        self,
        config: LLMConfig,
        mock_response_provider: Optional[MockResponseProvider] = None,
        mock_file: Optional[Path] = None,
    ) -> None:
        self.config = config
        self.last_reasoning_text: str = ""
        self.last_degraded_reason: str = ""
        self._mock_provider = mock_response_provider
        if self._mock_provider is None:
            env_mock = str(mock_file) if mock_file is not None else os.environ.get("VEW_LLM_MOCK_FILE", "").strip()
            if env_mock:
                self._mock_provider = _build_mock_provider_from_file(Path(env_mock))

    @property
    def is_mock(self) -> bool:
        return self._mock_provider is not None

    def _uses_deepseek_extra_protocol(self, model_name: str) -> bool:
        proto = self.config.thinking_protocol
        if proto == "deepseek_extra":
            return True
        if proto == "openai":
            return False
        hay = f"{self.config.base_url} {model_name}".lower()
        return any(k in hay for k in ("deepseek", "dashscope", "qwen", "volces", "volcengine", "ark.cn", "doubao"))

    def _apply_thinking_params(self, body: Dict[str, Any], model_name: str) -> bool:
        """根据配置向请求体注入推理参数，返回是否附加了可降级扩展字段。"""
        use_extra = self._uses_deepseek_extra_protocol(model_name)
        if self.config.enable_thinking:
            if use_extra:
                body["thinking"] = {"type": "enabled"}
                return True
            if self.config.reasoning_effort in ("low", "medium", "high"):
                body["reasoning_effort"] = self.config.reasoning_effort
                return True
            return False
        else:
            if self.config.thinking_protocol == "deepseek_extra":
                body["thinking"] = {"type": "disabled"}
                return True
            return False

    def _send_http_completion(self, url: str, body: Dict[str, Any], timeout_sec: int) -> Dict[str, Any]:
        payload_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url=url,
            data=payload_bytes,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            resp_text = resp.read().decode("utf-8", errors="replace")
        return json.loads(resp_text)

    def chat_completions_with_reasoning(
        self,
        messages: Sequence[Dict[str, str]],
        attempt: int = 0,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None,
    ) -> Tuple[str, str]:
        """发起单次对话补全请求，返回 (清洗后的主文本, 提取出的思考链文本)。"""
        self.last_reasoning_text = ""
        self.last_degraded_reason = ""
        msg_list = [{"role": str(m["role"]), "content": str(m["content"])} for m in messages]

        if self._mock_provider is not None:
            raw_mock = str(self._mock_provider(msg_list, attempt))
            cleaned, reasoning = extract_reasoning_and_clean_content(raw_mock)
            self.last_reasoning_text = reasoning
            return cleaned, reasoning

        if not self.config.api_key:
            raise LLMConfigError(
                "未配置 LLM API Key。请设置环境变量 VEW_LLM_API_KEY，"
                "或在 video-workflow/runtime/llm-config.yaml 中配置 api_key，"
                "或设置 VEW_LLM_MOCK_FILE 进行离线测试。"
            )

        model_name = (model or self.config.model).strip()
        url = f"{self.config.base_url}/chat/completions"
        temp = self.config.temperature if temperature is None else float(temperature)
        timeout_sec = max(self.config.timeout_seconds, THINKING_TIMEOUT_SECONDS) if self.config.enable_thinking else self.config.timeout_seconds

        body: Dict[str, Any] = {
            "model": model_name,
            "temperature": temp,
            "messages": msg_list,
        }
        if max_tokens is not None and int(max_tokens) > 0:
            body["max_tokens"] = int(max_tokens)

        has_thinking_extra = self._apply_thinking_params(body, model_name)

        try:
            data = self._send_http_completion(url, body, timeout_sec)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            # 若携带推理扩展参数导致上游 HTTP 400，自动剥离推理参数重试一次
            if exc.code == 400 and has_thinking_extra:
                body.pop("reasoning_effort", None)
                body.pop("thinking", None)
                self.last_degraded_reason = (
                    f"模型端点返回 HTTP 400 不支持推理扩展参数，已自动降级重试 ({err_body[:160]})"
                )
                logger.warning(self.last_degraded_reason)
                try:
                    data = self._send_http_completion(url, body, timeout_sec)
                except urllib.error.HTTPError as exc2:
                    err_body2 = exc2.read().decode("utf-8", errors="replace") if exc2.fp else ""
                    raise LLMRequestError(
                        f"LLM HTTP 错误 ({exc2.code}) 请求 {url}: {err_body2[:500]}"
                    ) from exc2
                except urllib.error.URLError as exc2:
                    raise LLMRequestError(f"LLM 网络请求失败 ({url}): {exc2.reason}") from exc2
                except TimeoutError as exc2:
                    raise LLMRequestError(f"LLM 请求超时 ({timeout_sec}s): {url}") from exc2
            else:
                raise LLMRequestError(
                    f"LLM HTTP 错误 ({exc.code}) 请求 {url}: {err_body[:500]}"
                ) from exc
        except urllib.error.URLError as exc:
            raise LLMRequestError(f"LLM 网络请求失败 ({url}): {exc.reason}") from exc
        except TimeoutError as exc:
            raise LLMRequestError(f"LLM 请求超时 ({timeout_sec}s): {url}") from exc

        try:
            choices = data.get("choices") or []
            if not choices:
                raise KeyError("choices 为空")
            msg_obj = choices[0].get("message") or {}
            raw_content = str(msg_obj.get("content") or "")
            raw_reasoning = msg_obj.get("reasoning_content") or msg_obj.get("reasoning") or ""
            cleaned, reasoning = extract_reasoning_and_clean_content(raw_content, str(raw_reasoning))
            self.last_reasoning_text = reasoning
            if not cleaned:
                raise ValueError("choices[0].message.content 清洗后为空")
            return cleaned, reasoning
        except Exception as exc:  # noqa: BLE001
            raise LLMRequestError(f"无法解析 OpenAI 兼容响应: {exc}") from exc

    def chat_completion(
        self,
        messages: Sequence[Dict[str, str]],
        attempt: int = 0,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None,
    ) -> str:
        """发起单次对话补全请求，返回已剥离 <think> 的 assistant 文本内容。"""
        cleaned, _ = self.chat_completions_with_reasoning(
            messages=messages,
            attempt=attempt,
            temperature=temperature,
            max_tokens=max_tokens,
            model=model,
        )
        return cleaned

    # 统一复数别名，避免调用点单复数命名不一致
    chat_completions = chat_completion

    def describe_image(
        self,
        image_path: Path,
        prompt: str = (
            "请用 1~2 句简洁中文描述这张产品截图/画面的真实 UI 内容、核心功能模块与视觉主体，"
            "不要编造不存在的功能，直接输出描述文本。"
        ),
        vision_model: Optional[str] = None,
    ) -> str:
        """调用多模态视觉模型识别图片内容（使用 vision_model > VEW_VISION_MODEL > model）。"""
        if self._mock_provider is not None:
            return str(self._mock_provider([{"role": "user", "content": f"[VISION:{image_path.name}] {prompt}"}], 0))

        if not self.config.api_key:
            raise LLMConfigError("未配置 LLM API Key，无法调用多模态视觉识意")

        ext = image_path.suffix.lower()
        mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
        b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        data_url = f"data:{mime};base64,{b64}"

        model_name = (
            (vision_model or "").strip()
            or self.config.vision_model
            or os.environ.get("VEW_VISION_MODEL", "").strip()
            or self.config.model
        )
        url = f"{self.config.base_url}/chat/completions"
        body = {
            "model": model_name,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
        }
        try:
            data = self._send_http_completion(url, body, self.config.timeout_seconds)
            msg_obj = ((data.get("choices") or [{}])[0].get("message") or {})
            cleaned, _ = extract_reasoning_and_clean_content(
                str(msg_obj.get("content") or ""),
                str(msg_obj.get("reasoning_content") or ""),
            )
            return cleaned
        except Exception as exc:  # noqa: BLE001
            raise LLMRequestError(f"多模态视觉识意失败 ({image_path.name}): {exc}") from exc

    def chat_with_validation(
        self,
        messages: Sequence[Dict[str, str]],
        validator: ValidationCallback,
        max_retries: Optional[int] = None,
    ) -> LLMGenerationResult:
        """执行带错误反馈的自愈重试循环；超过上限时抛出 LLMValidationExhaustedError。"""
        retries_limit = self.config.max_retries if max_retries is None else max(0, int(max_retries))
        conversation: List[Dict[str, str]] = [
            {"role": str(m["role"]), "content": str(m["content"])} for m in messages
        ]

        last_errors: List[str] = []
        last_raw = ""
        last_reasoning = ""
        for attempt in range(retries_limit + 1):
            raw_text, reasoning = self.chat_completions_with_reasoning(conversation, attempt=attempt)
            last_raw = raw_text
            last_reasoning = reasoning
            parsed, errors = validator(raw_text)
            if not errors:
                return LLMGenerationResult(
                    parsed=parsed,
                    raw_text=raw_text,
                    model=f"mock:{self.config.model}" if self.is_mock else self.config.model,
                    attempts=attempt + 1,
                    retries=attempt,
                    used_mock=self.is_mock,
                    reasoning_text=last_reasoning,
                )

            last_errors = list(errors)
            if attempt < retries_limit:
                error_bullets = "\n".join(f"- {e}" for e in last_errors)
                conversation.append({"role": "assistant", "content": raw_text})
                conversation.append(
                    {
                        "role": "user",
                        "content": (
                            "你上一次生成的 edit-blueprint 未通过确定性校验，发现以下错误：\n"
                            f"{error_bullets}\n\n"
                            "请严格修复上述全部问题，仅输出合法的完整 YAML（不要附加解释性文字），"
                            "确保所有 footage 镜头的 source_asset 均为输入素材清单中真实存在的文件名。"
                        ),
                    }
                )

        raise LLMValidationExhaustedError(
            message=(
                f"LLM 输出经 {retries_limit + 1} 次尝试（重试 {retries_limit} 次）仍未通过校验: "
                + "; ".join(last_errors)
            ),
            errors=last_errors,
            attempts=retries_limit + 1,
            last_raw_text=last_raw,
        )
