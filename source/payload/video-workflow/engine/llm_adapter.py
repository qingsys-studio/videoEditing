"""定点 LLM 认知适配器（OpenAI 兼容 /chat/completions）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import base64
import json
import logging
import os
import urllib.error
import urllib.request

from engine.storage.llm_config_loader import (
    DEFAULT_BASE_URL,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MODEL,
    DEFAULT_TEMPERATURE,
    DEFAULT_TIMEOUT_SECONDS,
    LLMAdapterError,
    LLMConfig,
    LLMConfigError,
    LLMGenerationResult,
    LLMRequestError,
    LLMValidationExhaustedError,
    MockResponseProvider,
    THINKING_TIMEOUT_SECONDS,
    VALID_REASONING_EFFORTS,
    VALID_THINKING_PROTOCOLS,
    ValidationCallback,
    _build_mock_provider_from_file,
    extract_reasoning_and_clean_content,
    load_llm_config,
)


logger = logging.getLogger(__name__)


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
        response_format: Optional[Dict[str, Any]] = None,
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

        body: Dict[str, Any] = {"model": model_name, "temperature": temp, "messages": msg_list}
        if max_tokens is not None and int(max_tokens) > 0:
            body["max_tokens"] = int(max_tokens)
        has_response_format = isinstance(response_format, dict) and bool(response_format)
        if has_response_format:
            body["response_format"] = response_format

        has_thinking_extra = self._apply_thinking_params(body, model_name)

        try:
            data = self._send_http_completion(url, body, timeout_sec)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            if exc.code == 400 and (has_thinking_extra or has_response_format):
                stripped: List[str] = []
                if has_thinking_extra:
                    body.pop("reasoning_effort", None)
                    body.pop("thinking", None)
                    stripped.append("推理扩展参数")
                if has_response_format:
                    body.pop("response_format", None)
                    stripped.append("response_format")
                self.last_degraded_reason = (
                    f"模型端点返回 HTTP 400 不支持 {'/'.join(stripped)}，已自动降级重试 ({err_body[:160]})"
                )
                logger.warning(self.last_degraded_reason)
                try:
                    data = self._send_http_completion(url, body, timeout_sec)
                except urllib.error.HTTPError as exc2:
                    err_body2 = exc2.read().decode("utf-8", errors="replace") if exc2.fp else ""
                    raise LLMRequestError(f"LLM HTTP 错误 ({exc2.code}) 请求 {url}: {err_body2[:500]}") from exc2
                except urllib.error.URLError as exc2:
                    raise LLMRequestError(f"LLM 网络请求失败 ({url}): {exc2.reason}") from exc2
                except TimeoutError as exc2:
                    raise LLMRequestError(f"LLM 请求超时 ({timeout_sec}s): {url}") from exc2
            else:
                raise LLMRequestError(f"LLM HTTP 错误 ({exc.code}) 请求 {url}: {err_body[:500]}") from exc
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
        response_format: Optional[Dict[str, Any]] = None,
    ) -> str:
        """发起单次对话补全请求，返回已剥离 <think> 的 assistant 文本内容。"""
        cleaned, _ = self.chat_completions_with_reasoning(
            messages=messages,
            attempt=attempt,
            temperature=temperature,
            max_tokens=max_tokens,
            model=model,
            response_format=response_format,
        )
        return cleaned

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

        effective_key = self.config.vision_api_key or self.config.api_key
        effective_base = (self.config.vision_base_url or self.config.base_url).rstrip("/")
        if not effective_key:
            raise LLMConfigError("未配置 LLM / Vision API Key，无法调用多模态视觉识意")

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
        url = f"{effective_base}/chat/completions"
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
            req = urllib.request.Request(
                url=url,
                data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {effective_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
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


__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_MODEL",
    "DEFAULT_TEMPERATURE",
    "DEFAULT_TIMEOUT_SECONDS",
    "LLMAdapterError",
    "LLMConfig",
    "LLMConfigError",
    "LLMGenerationResult",
    "LLMRequestError",
    "LLMValidationExhaustedError",
    "MockResponseProvider",
    "OpenAICompatibleAdapter",
    "THINKING_TIMEOUT_SECONDS",
    "VALID_REASONING_EFFORTS",
    "VALID_THINKING_PROTOCOLS",
    "ValidationCallback",
    "extract_reasoning_and_clean_content",
    "load_llm_config",
]
