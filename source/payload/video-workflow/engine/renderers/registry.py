"""可插拔渲染器注册表与 MotionStudio 自动探测配置。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional
import os

from engine.contracts.renderer_protocol import BaseRenderer
from engine.storage.atomic_io import safe_read_yaml


@dataclass(frozen=True)
class MotionStudioConfig:
    """外部 MotionStudio CLI 配置。"""

    cli_command: str = ""
    timeout_seconds: int = 60
    source: str = "none"


def load_motion_studio_config(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
    env: Optional[Dict[str, str]] = None,
) -> MotionStudioConfig:
    """按优先级探测 MotionStudio CLI：环境变量 > 工作区配置 > 全局配置 > 自动探测。"""
    environ = env if env is not None else os.environ
    wf = Path(workflow_root).resolve() if workflow_root is not None else Path(__file__).resolve().parents[2]
    cli_cmd, timeout, source = "", 60, "none"

    for label, cfg_path in (
        ("global", wf / "runtime" / "motion-studio.yaml"),
        (
            "workspace",
            (Path(workspace_root).resolve() / "video-workflow" / "runtime" / "motion-studio.yaml")
            if workspace_root
            else None,
        ),
    ):
        if cfg_path and cfg_path.is_file():
            data = safe_read_yaml(cfg_path, default={})
            if isinstance(data, dict):
                if data.get("cli_command"):
                    cli_cmd = str(data["cli_command"]).strip()
                    source = f"{label}:{cfg_path}"
                if data.get("timeout_seconds"):
                    timeout = int(data["timeout_seconds"])

    env_cli = str(environ.get("VEW_MOTION_STUDIO_CLI") or "").strip()
    if env_cli:
        cli_cmd, source = env_cli, "env:VEW_MOTION_STUDIO_CLI"

    if not cli_cmd and str(environ.get("VEW_MOTION_STUDIO_DISABLE_AUTODETECT") or "").strip() != "1":
        cand = wf.parent / "motion-studio" / "cli.mjs"
        if cand.is_file():
            cli_cmd, source = f'node "{cand}"', f"autodetect:{cand}"

    return MotionStudioConfig(cli_command=cli_cmd, timeout_seconds=timeout, source=source)


class RendererRegistry:
    """可插拔渲染器注册表，支持策略路由与就绪探测。"""

    def __init__(self) -> None:
        self._renderers: Dict[str, BaseRenderer] = {}

    def register(self, renderer: BaseRenderer) -> None:
        self._renderers[renderer.renderer_id] = renderer

    def get(self, renderer_id: str) -> Optional[BaseRenderer]:
        return self._renderers.get(renderer_id)

    def list_ids(self) -> List[str]:
        return list(self._renderers.keys())

    def resolve_preferred(self, preferred_id: str = "webview2_stage_runtime") -> Optional[BaseRenderer]:
        if preferred_id in self._renderers and self._renderers[preferred_id].is_available():
            return self._renderers[preferred_id]
        for r in self._renderers.values():
            if r.is_available():
                return r
        if preferred_id in self._renderers:
            return self._renderers[preferred_id]
        return next(iter(self._renderers.values()), None)


def build_default_registry(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
    studio_config: Optional[MotionStudioConfig] = None,
) -> RendererRegistry:
    """构建默认渲染器注册表（优先注册内嵌 WebView2Renderer，过渡期兼容 MotionStudioDSLRenderer）。"""
    from engine.renderers.motion_studio_dsl import MotionStudioDSLRenderer
    from engine.renderers.webview2_renderer import WebView2Renderer

    cfg = studio_config if studio_config is not None else load_motion_studio_config(workspace_root, workflow_root)
    reg = RendererRegistry()
    reg.register(WebView2Renderer(workflow_root=workflow_root))
    reg.register(MotionStudioDSLRenderer(cfg))
    return reg
