"""定点 LLM 认知适配器（OpenAI 兼容 /chat/completions）。

仅使用 Python 3.12 标准库（urllib.request / json / os）与 PyYAML，不引入任何额外第三方依赖。
支持：
- 配置优先级：环境变量 > 工作区 runtime/llm-config.yaml > 全局 runtime/llm-config.yaml
- 离线确定性 Mock：支持构造函数注入 mock_response_provider 或环境变量 VEW_LLM_MOCK_FILE
- 带错误反馈的自愈重试循环（默认 max_retries=2）
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import base64
import json
import os
import urllib.error
import urllib.request

import yaml


DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_TIMEOUT_SECONDS = 90
DEFAULT_MAX_RETRIES = 2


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
    temperature: float = DEFAULT_TEMPERATURE
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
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


MockResponseProvider = Callable[[List[Dict[str, str]], int], str]
ValidationCallback = Callable[[str], Tuple[Any, List[str]]]


def _load_yaml_optional(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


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
        "temperature": DEFAULT_TEMPERATURE,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "max_retries": DEFAULT_MAX_RETRIES,
    }
    sources: List[str] = []

    # 3. 全局配置文件（优先级最低）
    global_cfg_path = wf / "runtime" / "llm-config.yaml"
    if global_cfg_path.is_file():
        global_cfg = _load_yaml_optional(global_cfg_path)
        for k in merged:
            if k in global_cfg and global_cfg[k] not in (None, ""):
                merged[k] = global_cfg[k]
        sources.append(f"global:{global_cfg_path}")

    # 2. 工作区配置文件（优先级居中）
    if workspace_root is not None:
        ws_cfg_path = Path(workspace_root).resolve() / "video-workflow" / "runtime" / "llm-config.yaml"
        if ws_cfg_path.is_file() and ws_cfg_path != global_cfg_path:
            ws_cfg = _load_yaml_optional(ws_cfg_path)
            for k in merged:
                if k in ws_cfg and ws_cfg[k] not in (None, ""):
                    merged[k] = ws_cfg[k]
            sources.append(f"workspace:{ws_cfg_path}")

    # 1. 环境变量（优先级最高）
    env_map = {
        "api_key": "VEW_LLM_API_KEY",
        "base_url": "VEW_LLM_BASE_URL",
        "model": "VEW_LLM_MODEL",
        "temperature": "VEW_LLM_TEMPERATURE",
        "timeout_seconds": "VEW_LLM_TIMEOUT_SECONDS",
        "max_retries": "VEW_LLM_MAX_RETRIES",
    }
    env_used = False
    for key, env_name in env_map.items():
        val = environ.get(env_name)
        if val is not None and str(val).strip() != "":
            merged[key] = val.strip()
            env_used = True
    if env_used:
        sources.append("env")

    return LLMConfig(
        api_key=str(merged["api_key"]).strip(),
        base_url=str(merged["base_url"]).strip().rstrip("/"),
        model=str(merged["model"]).strip(),
        temperature=float(merged["temperature"]),
        timeout_seconds=int(merged["timeout_seconds"]),
        max_retries=int(merged["max_retries"]),
        source=",".join(sources) if sources else "default",
    )


def _build_mock_provider_from_file(mock_file: Path) -> MockResponseProvider:
    """从 VEW_LLM_MOCK_FILE 构造确定性 Mock 回调。

    支持：
    - JSON 数组（如 ["第1次回复", "第2次修正回复"]）：按 attempt 顺序返回，超出取最后一条
    - JSON 对象（含 choices[0].message.content 或 content 字段）
    - 普通文本（YAML / JSON 字符串）
    """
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
    """标准 OpenAI 兼容 /chat/completions 轻量适配器。"""

    def __init__(
        self,
        config: LLMConfig,
        mock_response_provider: Optional[MockResponseProvider] = None,
        mock_file: Optional[Path] = None,
    ) -> None:
        self.config = config
        self._mock_provider = mock_response_provider
        if self._mock_provider is None:
            env_mock = str(mock_file) if mock_file is not None else os.environ.get("VEW_LLM_MOCK_FILE", "").strip()
            if env_mock:
                self._mock_provider = _build_mock_provider_from_file(Path(env_mock))

    @property
    def is_mock(self) -> bool:
        return self._mock_provider is not None

    def chat_completion(self, messages: Sequence[Dict[str, str]], attempt: int = 0) -> str:
        """发起单次对话补全请求，返回 assistant 文本内容。"""
        msg_list = [{"role": str(m["role"]), "content": str(m["content"])} for m in messages]
        if self._mock_provider is not None:
            return str(self._mock_provider(msg_list, attempt))

        if not self.config.api_key:
            raise LLMConfigError(
                "未配置 LLM API Key。请设置环境变量 VEW_LLM_API_KEY，"
                "或在 video-workflow/runtime/llm-config.yaml 中配置 api_key，"
                "或设置 VEW_LLM_MOCK_FILE 进行离线测试。"
            )

        url = f"{self.config.base_url}/chat/completions"
        body = {
            "model": self.config.model,
            "temperature": self.config.temperature,
            "messages": msg_list,
        }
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
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                resp_text = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            raise LLMRequestError(
                f"LLM HTTP 错误 ({exc.code}) 请求 {url}: {err_body[:500]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMRequestError(f"LLM 网络请求失败 ({url}): {exc.reason}") from exc
        except TimeoutError as exc:
            raise LLMRequestError(f"LLM 请求超时 ({self.config.timeout_seconds}s): {url}") from exc

        try:
            data = json.loads(resp_text)
            choices = data.get("choices") or []
            if not choices:
                raise KeyError("choices 为空")
            content = (choices[0].get("message") or {}).get("content")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("choices[0].message.content 为空")
            return content
        except Exception as exc:  # noqa: BLE001
            raise LLMRequestError(f"无法解析 OpenAI 兼容响应: {exc}; 原始片段: {resp_text[:300]}") from exc

    def describe_image(
        self,
        image_path: Path,
        prompt: str = (
            "请用 1~2 句简洁中文描述这张产品截图/画面的真实 UI 内容、核心功能模块与视觉主体，"
            "不要编造不存在的功能，直接输出描述文本。"
        ),
        vision_model: Optional[str] = None,
    ) -> str:
        """调用多模态视觉模型识别图片内容（使用 VEW_VISION_MODEL 或当前模型）。"""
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
        req = urllib.request.Request(
            url=url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            return str(content).strip()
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
        for attempt in range(retries_limit + 1):
            raw_text = self.chat_completion(conversation, attempt=attempt)
            last_raw = raw_text
            parsed, errors = validator(raw_text)
            if not errors:
                return LLMGenerationResult(
                    parsed=parsed,
                    raw_text=raw_text,
                    model=f"mock:{self.config.model}" if self.is_mock else self.config.model,
                    attempts=attempt + 1,
                    retries=attempt,
                    used_mock=self.is_mock,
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
