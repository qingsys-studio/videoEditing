"""统一子进程监管器：按 run_id 管理活跃子进程池，提供硬超时、流式日志与进程树强杀。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set
import os
import re
import signal
import subprocess
import threading
import time


class ManagedSubprocessError(RuntimeError):
    """受监管子进程执行失败、超时或被取消异常。"""


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_URGENT_LOG_RE = re.compile(
    r"(bundl|render|frame|stitch|error|warn|\[motionstudio|composit|encode|\d+\s*/\s*\d+|\d+%)",
    re.IGNORECASE,
)


def strip_ansi(text: str) -> str:
    """清除终端输出中的 ANSI 颜色与控制转义序列。"""
    return _ANSI_RE.sub("", text or "")


def kill_process_tree(proc: subprocess.Popen[Any]) -> None:
    """强杀子进程及其整棵子进程树（Windows taskkill /F /T，POSIX killpg）。"""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
        except Exception:  # noqa: BLE001
            pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:  # noqa: BLE001
            pass
    try:
        proc.kill()
    except Exception:  # noqa: BLE001
        pass


class ProcessSupervisor:
    """按 run_id 维护活跃子进程池的线程安全监管器。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_run: Dict[str, Set[subprocess.Popen[Any]]] = {}

    def register(self, run_id: str, proc: subprocess.Popen[Any]) -> None:
        key = run_id or "default"
        with self._lock:
            self._by_run.setdefault(key, set()).add(proc)

    def unregister(self, run_id: str, proc: subprocess.Popen[Any]) -> None:
        key = run_id or "default"
        with self._lock:
            bucket = self._by_run.get(key)
            if bucket is not None:
                bucket.discard(proc)
                if not bucket:
                    self._by_run.pop(key, None)

    def active_count(self, run_id: Optional[str] = None) -> int:
        with self._lock:
            if run_id is not None:
                return len(self._by_run.get(run_id or "default", set()))
            return sum(len(s) for s in self._by_run.values())

    def cancel_run(self, run_id: str) -> int:
        """强杀指定 run_id 下的所有活跃子进程树，返回强杀数量。"""
        key = run_id or "default"
        with self._lock:
            procs = list(self._by_run.get(key, set()))
        killed = 0
        for p in procs:
            try:
                kill_process_tree(p)
                killed += 1
            except Exception:  # noqa: BLE001
                pass
        return killed

    def cancel_all(self) -> int:
        """强杀监管器中所有活跃子进程树。"""
        with self._lock:
            all_procs = [p for bucket in self._by_run.values() for p in bucket]
        killed = 0
        for p in all_procs:
            try:
                kill_process_tree(p)
                killed += 1
            except Exception:  # noqa: BLE001
                pass
        return killed

    def run_managed_subprocess(
        self,
        cmd: Sequence[str],
        *,
        run_id: str = "default",
        cwd: Optional[Path] = None,
        timeout: int = 120,
        cancel_event: Optional[threading.Event] = None,
        on_output_line: Optional[Callable[[str], None]] = None,
    ) -> subprocess.CompletedProcess[str]:
        """流式消费合并 stdout/stderr（防 64KB PIPE 死锁），支持硬超时与进程组强杀。"""
        popen_kwargs: Dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if cwd is not None:
            popen_kwargs["cwd"] = str(cwd)
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(list(cmd), **popen_kwargs)
        self.register(run_id, proc)

        output_lines: List[str] = []
        last_emit_ts = 0.0

        def _drain() -> None:
            nonlocal last_emit_ts
            stream = proc.stdout
            if stream is None:
                return
            try:
                for raw_line in iter(stream.readline, ""):
                    clean = strip_ansi(raw_line).strip()
                    if not clean:
                        continue
                    output_lines.append(clean)
                    if len(output_lines) > 400:
                        del output_lines[:-250]
                    if on_output_line is not None:
                        now = time.monotonic()
                        if _URGENT_LOG_RE.search(clean) or (now - last_emit_ts >= 0.5):
                            last_emit_ts = now
                            try:
                                on_output_line(clean[:200])
                            except Exception:  # noqa: BLE001
                                pass
            except Exception:  # noqa: BLE001
                pass
            finally:
                try:
                    stream.close()
                except Exception:  # noqa: BLE001
                    pass

        reader = threading.Thread(target=_drain, daemon=True)
        reader.start()

        start_ts = time.monotonic()
        timed_out = False
        cancelled = False
        try:
            while proc.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    kill_process_tree(proc)
                    break
                if timeout > 0 and (time.monotonic() - start_ts) >= timeout:
                    timed_out = True
                    kill_process_tree(proc)
                    break
                time.sleep(0.15)

            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                kill_process_tree(proc)
            reader.join(timeout=2.0)

            merged = "\n".join(output_lines)
            if cancelled or (cancel_event is not None and cancel_event.is_set()):
                raise ManagedSubprocessError("PIPELINE_CANCELLED: 用户已终止当前执行任务")
            if timed_out:
                raise ManagedSubprocessError(
                    f"子进程执行超时 (exit=TIMEOUT, limit={timeout}s 已强杀进程组): {' '.join(cmd)}\nOUTPUT:\n{merged[-1000:]}"
                )
            if proc.returncode != 0:
                raise ManagedSubprocessError(
                    f"子进程执行失败 (exit={proc.returncode}): {' '.join(cmd)}\nSTDERR:\n{merged[-1200:]}"
                )
            return subprocess.CompletedProcess(list(cmd), proc.returncode, merged, "")
        finally:
            self.unregister(run_id, proc)


# 进程级默认监管器单例
DEFAULT_SUPERVISOR = ProcessSupervisor()
