"""薄 HTTP/SSE 网关层包入口（严格单向依赖 pipeline / skills / storage / contracts）。"""

from engine.api.app import ENGINE_VERSION, EventBus, StudioAppContext

__all__ = [
    "ENGINE_VERSION",
    "EventBus",
    "StudioAppContext",
]
