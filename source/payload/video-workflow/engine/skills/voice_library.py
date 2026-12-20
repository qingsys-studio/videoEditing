"""内置免费配音音色 + 用户本地配音素材库路径扫描 + 真人干声上传管理。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import re

from engine.storage.config_store import load_studio_settings

VOICE_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}

BUILTIN_VOICE_PRESETS: List[Dict[str, str]] = [
    {"id": "zh-CN-YunxiNeural", "label": "云希 · 沉稳科技男声 (免费默认)", "style": "tech_explainer"},
    {"id": "zh-CN-XiaoxiaoNeural", "label": "晓晓 · 清晰活力女声 (科普/种草)", "style": "bright_explainer"},
    {"id": "zh-CN-YunjianNeural", "label": "云健 · 宣传片解说男声 (强张力)", "style": "promo_bold"},
    {"id": "zh-CN-XiaoyiNeural", "label": "晓伊 · 温和叙事女声 (人文/故事)", "style": "warm_narrative"},
    {"id": "zh-CN-YunyangNeural", "label": "云扬 · 专业新闻播报男声", "style": "news_pro"},
]


def _safe_filename(name: str, default_ext: str = ".wav") -> str:
    clean = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", Path(name).name).strip("._")
    if not clean:
        clean = f"upload{default_ext}"
    if "." not in clean:
        clean += default_ext
    return clean


def list_local_voice_files(workflow_root: Path, workspace_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """扫描全局导入配音 + 用户绑定的本地配音素材库目录与当前工作区上传的真人干声录音。"""
    items: List[Dict[str, Any]] = []
    global_custom = workflow_root / "runtime" / "voices" / "custom"
    if global_custom.is_dir():
        for entry in sorted(global_custom.iterdir()):
            if entry.is_file() and entry.suffix.lower() in VOICE_EXTS:
                items.append(
                    {
                        "id": f"imported_voice:{entry.name}",
                        "name": entry.name,
                        "source": "imported",
                        "file_path": str(entry.resolve()),
                        "size_bytes": entry.stat().st_size,
                    }
                )
    st = load_studio_settings(workflow_root)
    custom_dir_str = str(st.get("custom_voice_dir") or "").strip()
    if custom_dir_str and Path(custom_dir_str).is_dir():
        for entry in sorted(Path(custom_dir_str).rglob("*")):
            if entry.is_file() and entry.suffix.lower() in VOICE_EXTS:
                items.append(
                    {
                        "id": f"local_voice:{entry.name}",
                        "name": entry.name,
                        "source": "local_library",
                        "file_path": str(entry.resolve()),
                        "size_bytes": entry.stat().st_size,
                    }
                )
    if workspace_root is not None:
        up_dir = workspace_root / "video-workflow" / "production" / "voice-uploads"
        if up_dir.is_dir():
            for entry in sorted(up_dir.iterdir()):
                if entry.is_file() and entry.suffix.lower() in VOICE_EXTS:
                    items.append(
                        {
                            "id": f"uploaded_voice:{entry.name}",
                            "name": entry.name,
                            "source": "uploaded_human",
                            "file_path": str(entry.resolve()),
                            "size_bytes": entry.stat().st_size,
                        }
                    )
    return items


def save_uploaded_voice_file(workspace_root: Path, filename: str, raw_bytes: bytes) -> Path:
    """保存用户上传的真人干声录音至工作区 production/voice-uploads/。"""
    up_dir = workspace_root / "video-workflow" / "production" / "voice-uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    target = up_dir / _safe_filename(filename, default_ext=".wav")
    target.write_bytes(raw_bytes)
    return target.resolve()


def save_uploaded_bgm_file(workspace_root: Path, filename: str, raw_bytes: bytes) -> Path:
    """保存用户上传的自定义背景音乐至工作区 production/bgm-uploads/。"""
    up_dir = workspace_root / "video-workflow" / "production" / "bgm-uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    target = up_dir / _safe_filename(filename, default_ext=".mp3")
    target.write_bytes(raw_bytes)
    return target.resolve()
