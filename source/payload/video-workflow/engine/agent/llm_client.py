"""流式 OpenAI 兼容 LLM 客户端（SSE 逐块解析 + AbortRegistry 实时中断 + 400 降级）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Generator, List, Optional, Sequence
import json
import threading
import urllib.error
import urllib.request

from engine.llm_adapter import LLMConfig, THINKING_TIMEOUT_SECONDS


class StreamAbortedError(RuntimeError):
    """流式生成被用户主动中断。"""


@dataclass
class StreamEvent:
    """标准化流式事件：thinking_delta | content_delta | tool_calls | done。"""

    kind: str
    text: str = ""
    tool_calls: Optional[List[Dict[str, Any]]] = None
    degraded_reason: str = ""


class AbortRegistry:
    """按 stream_id 跟踪活跃 HTTP 响应连接与取消事件，实现毫秒级中断。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: Dict[str, threading.Event] = {}
        self._sockets: Dict[str, Any] = {}

    def create(self, stream_id: str) -> threading.Event:
        ev = threading.Event()
        with self._lock:
            self._events[stream_id] = ev
        return ev

    def bind_response(self, stream_id: str, resp: Any) -> None:
        with self._lock:
            self._sockets[stream_id] = resp

    def abort(self, stream_id: str) -> bool:
        with self._lock:
            ev = self._events.get(stream_id)
            resp = self._sockets.get(stream_id)
        if ev is None:
            return False
        ev.set()
        if resp is not None:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass
        return True

    def is_aborted(self, stream_id: str) -> bool:
        with self._lock:
            ev = self._events.get(stream_id)
        return bool(ev is not None and ev.is_set())

    def release(self, stream_id: str) -> None:
        with self._lock:
            self._events.pop(stream_id, None)
            self._sockets.pop(stream_id, None)


DEFAULT_ABORT_REGISTRY = AbortRegistry()


class _ThinkTagSplitter:
    """流式状态机：实时分离正文中的 <think>...</think> 区块，避免跨 chunk 断裂。"""

    def __init__(self) -> None:
        self._in_think = False
        self._buf = ""

    def feed(self, chunk: str) -> List[StreamEvent]:
        self._buf += chunk
        events: List[StreamEvent] = []
        while self._buf:
            if not self._in_think:
                idx = self._buf.find("<think>")
                if idx != -1:
                    if idx > 0:
                        events.append(StreamEvent("content_delta", self._buf[:idx]))
                    self._buf = self._buf[idx + len("<think>") :]
                    self._in_think = True
                    continue
                # 保留末尾可能是不完整的 <think> 前缀
                safe = max(0, len(self._buf) - 7)
                if safe > 0:
                    events.append(StreamEvent("content_delta", self._buf[:safe]))
                    self._buf = self._buf[safe:]
                break
            else:
                idx = self._buf.find("</think>")
                if idx != -1:
                    if idx > 0:
                        events.append(StreamEvent("thinking_delta", self._buf[:idx]))
                    self._buf = self._buf[idx + len("</think>") :]
                    self._in_think = False
                    continue
                safe = max(0, len(self._buf) - 8)
                if safe > 0:
                    events.append(StreamEvent("thinking_delta", self._buf[:safe]))
                    self._buf = self._buf[safe:]
                break
        return events

    def flush(self) -> List[StreamEvent]:
        if not self._buf:
            return []
        kind = "thinking_delta" if self._in_think else "content_delta"
        out = [StreamEvent(kind, self._buf)]
        self._buf = ""
        return out


class StreamingLLMClient:
    """OpenAI 兼容流式客户端，支持 Function Calling、实时中断与 HTTP 400 自动降级。"""

    def __init__(
        self,
        config: LLMConfig,
        abort_registry: Optional[AbortRegistry] = None,
        mock_stream_provider: Optional[Callable[[List[Dict[str, Any]], List[Dict[str, Any]]], Sequence[StreamEvent]]] = None,
    ) -> None:
        self.config = config
        self.abort_registry = abort_registry or DEFAULT_ABORT_REGISTRY
        self._mock_stream_provider = mock_stream_provider

    def _build_body(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
        include_thinking: bool,
        include_tools: bool,
    ) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        if include_tools and tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if include_thinking and self.config.enable_thinking:
            hay = f"{self.config.base_url} {self.config.model}".lower()
            is_extra = self.config.thinking_protocol == "deepseek_extra" or (
                self.config.thinking_protocol == "auto"
                and any(k in hay for k in ("deepseek", "dashscope", "qwen", "volces", "volcengine", "ark.cn"))
            )
            if is_extra:
                body["thinking"] = {"type": "enabled"}
            elif self.config.reasoning_effort in ("low", "medium", "high"):
                body["reasoning_effort"] = self.config.reasoning_effort
        return body

    def _open_stream(self, url: str, body: Dict[str, Any], timeout_sec: int) -> Any:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url=url,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "Authorization": f"Bearer {self.config.api_key}",
            },
        )
        return urllib.request.urlopen(req, timeout=timeout_sec)

    def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        stream_id: str = "",
        temperature: float = 0.25,
    ) -> Generator[StreamEvent, None, None]:
        """流式产出 thinking_delta / content_delta / tool_calls / done。"""
        if self._mock_stream_provider is not None:
            for ev in self._mock_stream_provider(messages, tools or []):
                if stream_id and self.abort_registry.is_aborted(stream_id):
                    raise StreamAbortedError("用户已中止流式生成")
                yield ev
            return

        if not self.config.api_key:
            raise RuntimeError("未配置 LLM API Key，请点击右上角「LLM 未配置」完成模型设置。")

        url = f"{self.config.base_url}/chat/completions"
        timeout_sec = (
            max(self.config.timeout_seconds, THINKING_TIMEOUT_SECONDS)
            if self.config.enable_thinking
            else self.config.timeout_seconds
        )
        degraded_reason = ""
        body = self._build_body(messages, tools, temperature, include_thinking=True, include_tools=bool(tools))

        try:
            resp = self._open_stream(url, body, timeout_sec)
        except urllib.error.HTTPError as exc:
            err_txt = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            if exc.code == 400 and (tools or self.config.enable_thinking):
                # 降级重试：剥离可能不兼容的 tools 与推理扩展参数
                body_fallback = self._build_body(messages, tools, temperature, include_thinking=False, include_tools=False)
                degraded_reason = f"上游返回 HTTP 400，已自动降级为纯文本流式模式 ({err_txt[:120]})"
                resp = self._open_stream(url, body_fallback, timeout_sec)
            else:
                raise RuntimeError(f"LLM 流式请求失败 (HTTP {exc.code}): {err_txt[:300]}") from exc

        if stream_id:
            self.abort_registry.bind_response(stream_id, resp)

        splitter = _ThinkTagSplitter()
        tool_acc: Dict[int, Dict[str, Any]] = {}
        try:
            with resp:
                for raw_line in resp:
                    if stream_id and self.abort_registry.is_aborted(stream_id):
                        raise StreamAbortedError("用户已中止流式生成")
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    payload_str = line[5:].strip()
                    if payload_str == "[DONE]":
                        break
                    try:
                        chunk_obj = json.loads(payload_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk_obj.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}

                    reason_part = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if reason_part:
                        yield StreamEvent("thinking_delta", str(reason_part))

                    content_part = delta.get("content") or ""
                    if content_part:
                        for ev in splitter.feed(str(content_part)):
                            yield ev

                    for tc in delta.get("tool_calls") or []:
                        idx = int(tc.get("index", 0))
                        slot = tool_acc.setdefault(
                            idx,
                            {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                        )
                        if tc.get("id"):
                            slot["id"] = str(tc["id"])
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            slot["function"]["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            slot["function"]["arguments"] += str(fn["arguments"])
        except StreamAbortedError:
            raise
        except OSError as exc:
            if stream_id and self.abort_registry.is_aborted(stream_id):
                raise StreamAbortedError("用户已中止流式生成") from exc
            raise RuntimeError(f"LLM 流式连接中断: {exc}") from exc

        for ev in splitter.flush():
            yield ev

        if tool_acc:
            ordered = [tool_acc[k] for k in sorted(tool_acc.keys())]
            yield StreamEvent("tool_calls", tool_calls=ordered, degraded_reason=degraded_reason)
        yield StreamEvent("done", degraded_reason=degraded_reason)
