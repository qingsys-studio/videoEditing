"""进程级线程互斥 + 唯一临时文件 + Windows 退避重试的统一原子文件 IO。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional
import hashlib
import json
import os
import threading
import time
import uuid

import yaml

# 进程级可重入锁，彻底消除 Windows 下多线程并发写/读触发 WinError 5 / WinError 32
_IO_LOCK = threading.RLock()


def sha256_file(path: Path) -> Optional[str]:
    """计算文件 SHA256 十六进制摘要；文件不存在时返回 None。"""
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with _IO_LOCK:
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
    return digest.hexdigest()


def atomic_write_text(
    path: Path,
    content: str,
    max_retries: int = 12,
    base_delay_sec: float = 0.02,
) -> None:
    """原子写入 UTF-8 文本文件（唯一 PID+UUID 临时文件 + fsync + PermissionError 退避重试）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with _IO_LOCK:
        tmp_path = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:12]}.tmp")
        try:
            with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError:
                    pass
            last_exc: Optional[PermissionError] = None
            for attempt in range(1, max(1, max_retries) + 1):
                try:
                    os.replace(tmp_path, path)
                    last_exc = None
                    break
                except PermissionError as exc:
                    last_exc = exc
                    if attempt >= max_retries:
                        raise
                    time.sleep(min(0.24, base_delay_sec * attempt))
            if last_exc is not None:
                raise last_exc
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def atomic_write_json(
    path: Path,
    payload: Any,
    max_retries: int = 12,
    base_delay_sec: float = 0.02,
) -> None:
    """原子写入格式化 JSON 文件。"""
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(path, encoded, max_retries=max_retries, base_delay_sec=base_delay_sec)


def atomic_write_yaml(
    path: Path,
    payload: Any,
    max_retries: int = 12,
    base_delay_sec: float = 0.02,
) -> None:
    """原子写入 UTF-8 YAML 文件。"""
    encoded = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
    atomic_write_text(path, encoded, max_retries=max_retries, base_delay_sec=base_delay_sec)


def safe_read_json(
    path: Path,
    default: Any = None,
    max_retries: int = 6,
    base_delay_sec: float = 0.02,
) -> Any:
    """在互斥锁保护下安全读取 JSON 文件，读完立即关闭句柄。"""
    if not path.is_file():
        return default
    with _IO_LOCK:
        for attempt in range(1, max(1, max_retries) + 1):
            try:
                with path.open("r", encoding="utf-8-sig") as fh:
                    return json.load(fh)
            except PermissionError:
                if attempt >= max_retries:
                    raise
                time.sleep(min(0.12, base_delay_sec * attempt))
    return default


def safe_read_yaml(
    path: Path,
    default: Any = None,
    max_retries: int = 6,
    base_delay_sec: float = 0.02,
) -> Any:
    """在互斥锁保护下安全读取 YAML 文件，读完立即关闭句柄。"""
    if not path.is_file():
        return default
    with _IO_LOCK:
        for attempt in range(1, max(1, max_retries) + 1):
            try:
                with path.open("r", encoding="utf-8-sig") as fh:
                    loaded = yaml.safe_load(fh)
                    return default if loaded is None else loaded
            except PermissionError:
                if attempt >= max_retries:
                    raise
                time.sleep(min(0.12, base_delay_sec * attempt))
    return default
