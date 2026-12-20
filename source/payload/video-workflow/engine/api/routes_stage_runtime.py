"""L4 API 层：纯静态 stage-runtime 资源包服务（供右侧预览窗实时拖拽与离屏渲染复用）。"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple
import mimetypes


def resolve_stage_runtime_dist_dir() -> Optional[Path]:
    """按打包态（app/stage-runtime）→ 开发态（<repo>/stage-runtime/dist）顺序定位纯静态舞台包。"""
    here = Path(__file__).resolve()
    for parent in here.parents:
        for candidate in (
            parent / "stage-runtime" / "dist",
            parent / "stage-runtime",
        ):
            if (candidate / "index.html").is_file():
                return candidate
    return None


def read_stage_runtime_asset(request_path: str) -> Optional[Tuple[bytes, str]]:
    """安全读取 /stage-runtime/<rel> 静态文件，防路径穿越。"""
    dist_dir = resolve_stage_runtime_dist_dir()
    if dist_dir is None:
        return None
    rel = request_path[len("/stage-runtime") :].lstrip("/") or "index.html"
    target = (dist_dir / rel).resolve()
    try:
        target.relative_to(dist_dir.resolve())
    except ValueError:
        return None
    if not target.is_file():
        return None
    ctype, _ = mimetypes.guess_type(str(target))
    if target.suffix.lower() == ".js":
        ctype = "application/javascript; charset=utf-8"
    elif target.suffix.lower() == ".css":
        ctype = "text/css; charset=utf-8"
    elif target.suffix.lower() == ".html":
        ctype = "text/html; charset=utf-8"
    return target.read_bytes(), (ctype or "application/octet-stream")
