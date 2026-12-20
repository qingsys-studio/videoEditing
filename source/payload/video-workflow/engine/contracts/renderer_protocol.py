"""可插拔渲染器统一插件协议（BaseRenderer / RenderShotRequest / RenderShotResult）。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import threading

from engine.contracts.scene_dsl import SceneDSL

RENDER_STATUS_RENDERED = "RENDERED"
RENDER_STATUS_CACHED = "CACHED"
RENDER_STATUS_DEGRADED_FALLBACK = "DEGRADED_FALLBACK"
RENDER_STATUS_FAILED = "FAILED"


@dataclass
class RenderShotRequest:
    """传给渲染器的标准化单镜渲染请求。"""

    shot_id: str
    beat_id: str
    dsl: SceneDSL
    out_clip_path: Path
    work_dir: Path
    workspace_root: Path
    workflow_root: Path
    media_input: Optional[Path] = None
    run_id: str = "default"
    timeout_seconds: int = 60
    dry_run: bool = False
    media_server_base_url: str = ""
    cancel_event: Optional[threading.Event] = None
    on_output_line: Optional[Callable[[str], None]] = None


@dataclass
class RenderShotResult:
    """渲染器单镜执行回执（显式区分正常/缓存/降级占位/失败）。"""

    shot_id: str
    clip_path: Path
    status: str  # RENDERED | CACHED | DEGRADED_FALLBACK | FAILED
    render_mode: str  # dsl_3d | cached | experimental_tsx | degraded_placeholder | dry_run
    duration_sec: float
    cache_key: str = ""
    degrade_reason: str = ""
    sfx_cues: List[Dict[str, Any]] = field(default_factory=list)
    custom_scene_file: Optional[str] = None
    elapsed_ms: int = 0


class BaseRenderer(ABC):
    """所有视频/动画镜头渲染后端必须实现的统一插件接口。"""

    renderer_id: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """检查该渲染器在当前宿主机环境是否就绪。"""

    @abstractmethod
    def render_shot(self, request: RenderShotRequest) -> RenderShotResult:
        """根据 SceneDSL 渲染单镜视频片段并返回明确状态。"""


@dataclass
class FrameBridgeRenderRequest:
    """DIP 抽象请求：由 L3 WebView2Renderer 发往 L4 宿主离屏步进桥。"""

    spec_json_path: Path
    output_mp4_path: Path
    report_json_path: Path
    width: int = 1920
    height: int = 1080
    fps: int = 30
    frame_count: int = 90
    asset_base_url: str = ""
    run_id: str = "default"
    timeout_seconds: int = 90
    cancel_event: Optional[threading.Event] = None
    on_output_line: Optional[Callable[[str], None]] = None


@dataclass
class FrameBridgeRenderResult:
    """DIP 离屏步进桥执行回执。"""

    ok: bool
    output_mp4_path: Path
    elapsed_ms: int = 0
    avg_ms_per_frame: float = 0.0
    error: str = ""


class FrameRendererBridge(ABC):
    """L0 依赖反转抽象协议（DIP）：隔离 L3 渲染器与 L4 .NET 10 离屏 WebView2 宿主实现。"""

    @abstractmethod
    def is_ready(self) -> bool:
        """检查宿主机离屏步进桥与静态 stage-runtime 是否就绪。"""

    @abstractmethod
    def render_spec_to_mp4(self, req: FrameBridgeRenderRequest) -> FrameBridgeRenderResult:
        """驱动离屏步进桥渲染指定 JSON 场景规格并直灌 FFmpeg 输出 bt709 MP4。"""
