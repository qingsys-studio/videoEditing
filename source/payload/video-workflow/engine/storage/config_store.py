"""全局与工作区配置存储（llm-config / motion-studio / studio-settings / recent-workspaces）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import os

from engine.storage.atomic_io import (
    atomic_write_json,
    atomic_write_yaml,
    safe_read_json,
    safe_read_yaml,
)


def mask_secret(secret: str) -> str:
    """将 API Key 脱敏展示，严禁回传明文密钥给前端。"""
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}****{s[-4:]}"


def get_recent_workspaces_file() -> Path:
    """定位用户级最近工作区列表文件（保存在 %LOCALAPPDATA%，绝不污染源码或安装包）。"""
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".clipforge")
    return Path(local_app) / "ClipForgeStudio" / "recent-workspaces.json"


def load_recent_workspaces() -> List[str]:
    """读取最近打开的有效工作区列表（权限受限时安全返回空列表）。"""
    rf = get_recent_workspaces_file()
    try:
        data = safe_read_json(rf, default=[])
    except OSError:
        return []
    if not isinstance(data, list):
        return []
    out: List[str] = []
    for p in data:
        if isinstance(p, str):
            try:
                if Path(p).is_dir():
                    out.append(p)
            except OSError:
                continue
    return out[:8]


def record_recent_workspace(ws: Path) -> None:
    """原子记录最近打开的工作区目录。"""
    rf = get_recent_workspaces_file()
    cur = load_recent_workspaces()
    s = str(ws.resolve())
    cur = [s] + [x for x in cur if x != s]
    try:
        atomic_write_json(rf, cur[:8])
    except OSError:
        pass


def load_studio_settings(workflow_root: Path) -> Dict[str, Any]:
    """读取 studio-settings.yaml（TTS 默认音色等工作台偏好）。"""
    p = workflow_root / "runtime" / "studio-settings.yaml"
    data = safe_read_yaml(p, default={})
    return data if isinstance(data, dict) else {}


def save_studio_settings(workflow_root: Path, patch: Dict[str, Any]) -> Dict[str, Any]:
    """原子合并保存 studio-settings.yaml。"""
    p = workflow_root / "runtime" / "studio-settings.yaml"
    existing = load_studio_settings(workflow_root)
    existing.update(patch)
    atomic_write_yaml(p, existing)
    return existing


def load_llm_yaml(workflow_root: Path) -> Dict[str, Any]:
    """读取全局 runtime/llm-config.yaml 原始字典。"""
    p = workflow_root / "runtime" / "llm-config.yaml"
    data = safe_read_yaml(p, default={})
    return data if isinstance(data, dict) else {}


def save_llm_yaml(workflow_root: Path, llm_payload: Dict[str, Any]) -> Dict[str, Any]:
    """安全合并保存 llm-config.yaml（保留未修改的脱敏密钥）。"""
    p = workflow_root / "runtime" / "llm-config.yaml"
    existing = load_llm_yaml(workflow_root)

    api_key = str(llm_payload.get("api_key") or "").strip()
    if api_key and "****" not in api_key:
        existing["api_key"] = api_key
    elif "api_key" in llm_payload and api_key == "":
        existing["api_key"] = ""

    for field in ("base_url", "model", "vision_model", "vision_base_url", "reasoning_effort", "thinking_protocol"):
        if field in llm_payload and llm_payload[field] is not None:
            existing[field] = str(llm_payload[field]).strip()

    vision_api_key = str(llm_payload.get("vision_api_key") or "").strip()
    if "vision_api_key" in llm_payload:
        if vision_api_key == "":
            existing["vision_api_key"] = ""
        elif "****" not in vision_api_key:
            existing["vision_api_key"] = vision_api_key

    if "enable_thinking" in llm_payload:
        existing["enable_thinking"] = bool(llm_payload["enable_thinking"])
    if "temperature" in llm_payload and llm_payload["temperature"] is not None:
        existing["temperature"] = float(llm_payload["temperature"])
    if "timeout_seconds" in llm_payload and llm_payload["timeout_seconds"] is not None:
        existing["timeout_seconds"] = int(llm_payload["timeout_seconds"])

    atomic_write_yaml(p, existing)
    return existing


def detect_motion_studio_cli(workflow_root: Path) -> str:
    """自动探测同级目录可用的过渡期 MotionStudio cli.mjs（严禁硬编码宿主机绝对路径）。"""
    cand = workflow_root.parent / "motion-studio" / "cli.mjs"
    if cand.is_file():
        return str(cand.resolve())
    return ""


def save_motion_studio_yaml(
    workflow_root: Path,
    cli_path_or_dir: str = "",
    cli_command: str = "",
    timeout_seconds: Optional[int] = None,
    auto_detect: bool = False,
) -> Dict[str, Any]:
    """原子保存 runtime/motion-studio.yaml（支持传目录、cli.mjs 路径或自动探测）。"""
    p = workflow_root / "runtime" / "motion-studio.yaml"
    existing = safe_read_yaml(p, default={})
    if not isinstance(existing, dict):
        existing = {}

    if auto_detect:
        detected = detect_motion_studio_cli(workflow_root)
        if detected:
            cli_command = f'node "{detected}"'

    raw_path = (cli_path_or_dir or "").strip()
    if raw_path and not cli_command:
        cand = Path(raw_path)
        if cand.is_dir() and (cand / "cli.mjs").is_file():
            cand = cand / "cli.mjs"
        if cand.is_file():
            cli_command = f'node "{cand.resolve()}"'
        else:
            cli_command = raw_path

    if cli_command:
        existing["cli_command"] = cli_command
    elif raw_path == "" and not auto_detect and cli_command == "":
        existing["cli_command"] = ""

    if timeout_seconds is not None and int(timeout_seconds) > 0:
        existing["timeout_seconds"] = int(timeout_seconds)

    atomic_write_yaml(p, existing)
    return existing


def build_config_snapshot(workflow_root: Path) -> Dict[str, Any]:
    """生成用于锁入 Run 的不可变配置快照（脱敏处理，不含明文 API Key）。"""
    llm = load_llm_yaml(workflow_root)
    studio = load_studio_settings(workflow_root)
    ms = safe_read_yaml(workflow_root / "runtime" / "motion-studio.yaml", default={})
    if not isinstance(ms, dict):
        ms = {}
    return {
        "llm": {
            "base_url": str(llm.get("base_url") or ""),
            "model": str(llm.get("model") or ""),
            "vision_model": str(llm.get("vision_model") or ""),
            "enable_thinking": bool(llm.get("enable_thinking", False)),
            "reasoning_effort": str(llm.get("reasoning_effort") or "medium"),
            "has_api_key": bool(llm.get("api_key")),
        },
        "tts": {
            "voice": str(studio.get("tts_voice") or "zh-CN-YunxiNeural"),
        },
        "motion_studio": {
            "cli_command": str(ms.get("cli_command") or ""),
            "timeout_seconds": int(ms.get("timeout_seconds") or 60),
        },
    }
