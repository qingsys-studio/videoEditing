"""向后兼容 HTTP/SSE 服务入口壳（所有实现已拆分至 engine/api/*、engine/skills/* 与 engine/pipeline/*）。"""

from __future__ import annotations

from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Optional, Tuple

from engine.api.app import ENGINE_VERSION, EventBus, StudioAppContext
from engine.api.http_handler import create_http_server

# 向后兼容旧类型名
StudioContext = StudioAppContext


def create_studio_server(
    workflow_root: Path,
    default_workspace: Optional[Path] = None,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> Tuple[ThreadingHTTPServer, StudioAppContext]:
    """创建本地 HTTP + SSE 导演台服务实例（供 cli.py serve 与单元测试调用）。"""
    return create_http_server(
        workflow_root=workflow_root,
        default_workspace=default_workspace,
        host=host,
        port=port,
    )


def run_studio_server(
    workflow_root: Path,
    default_workspace: Optional[Path] = None,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> int:
    """阻塞运行本地导演台 HTTP/SSE 服务并返回退出码（供 cli.py serve 与桌面宿主调用）。"""
    server, _ctx = create_studio_server(
        workflow_root=workflow_root,
        default_workspace=default_workspace,
        host=host,
        port=port,
    )
    print(f"ClipForge Studio Server v{ENGINE_VERSION} listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


serve_studio = run_studio_server


__all__ = [
    "ENGINE_VERSION",
    "EventBus",
    "StudioAppContext",
    "StudioContext",
    "create_studio_server",
    "run_studio_server",
    "serve_studio",
]
