"""API 应用上下文与内存 SSE EventBus（依赖注入组装中心，严禁直接写状态文件）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import queue
import threading

from engine.contracts.run_models import utc_now_iso
from engine.pipeline.command_bus import CommandBus
from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR, ProcessSupervisor, strip_ansi

def _resolve_engine_version() -> str:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "VERSION",
        here.parents[4] / "VERSION" if len(here.parents) > 4 else here.parents[2] / "VERSION",
    ]
    for p in candidates:
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                return txt
    return "0.7.0"


ENGINE_VERSION = _resolve_engine_version()


class EventBus:
    """进程内线程安全 SSE 事件广播总线。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[queue.Queue[Dict[str, Any]]] = []

    def subscribe(self) -> queue.Queue[Dict[str, Any]]:
        q: queue.Queue[Dict[str, Any]] = queue.Queue(maxsize=128)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[Dict[str, Any]]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(self, event: str, data: Any) -> None:
        payload = {"event": event, "data": data}
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except queue.Empty:
                    pass


class StudioAppContext:
    """轻量服务容器：持有工作区指针、CommandBus、ProcessSupervisor 与 EventBus。"""

    def __init__(
        self,
        workflow_root: Path,
        default_workspace: Optional[Path] = None,
        supervisor: Optional[ProcessSupervisor] = None,
    ) -> None:
        self.workflow_root = Path(workflow_root).resolve()
        self.supervisor = supervisor or DEFAULT_SUPERVISOR
        self.command_bus = CommandBus(workflow_root=self.workflow_root, supervisor=self.supervisor)
        self.event_bus = EventBus()

        self._lock = threading.Lock()
        self._pipeline_lock = threading.Lock()
        self._pipeline_running = False
        self._cancel_event = threading.Event()
        self._live_progress: Dict[str, Any] = {}
        self._recent_logs: List[Dict[str, str]] = []
        self._active_workspace: Optional[Path] = (
            Path(default_workspace).resolve() if default_workspace else None
        )

    @property
    def active_workspace(self) -> Optional[Path]:
        with self._lock:
            return self._active_workspace

    def set_active_workspace(self, path: Path) -> None:
        with self._lock:
            self._active_workspace = Path(path).resolve()

    @property
    def is_pipeline_running(self) -> bool:
        with self._lock:
            return self._pipeline_running

    def set_pipeline_running(self, flag: bool) -> None:
        with self._lock:
            self._pipeline_running = flag

    def set_live_progress(self, progress: Dict[str, Any]) -> None:
        with self._lock:
            self._live_progress = dict(progress)

    def get_live_progress(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._live_progress)

    def get_recent_logs(self, limit: int = 40) -> List[Dict[str, str]]:
        with self._lock:
            return list(self._recent_logs[-limit:])

    def append_log(self, level: str, message: str) -> None:
        clean = strip_ansi(message).strip()
        if not clean:
            return
        entry = {"timestamp": utc_now_iso(), "level": level, "message": clean}
        with self._lock:
            self._recent_logs.append(entry)
            if len(self._recent_logs) > 80:
                self._recent_logs = self._recent_logs[-80:]
        self.event_bus.publish("log", entry)
