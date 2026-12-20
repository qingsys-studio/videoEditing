"""L2 感知层：SequenceFrameAnalyzer —— 统一连拍 PNG 与 .mp4 8–10fps 灰度流分析及外置缓存管理。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import hashlib
import shutil
import subprocess

from engine.contracts.perception_models import SequenceFrameAnalysis
from engine.perception.frame_diff_core import analyze_gray_frames
from engine.storage.atomic_io import atomic_write_json, safe_read_json


DEFAULT_SAMPLE_FPS = 8.0
DEFAULT_GRAY_WIDTH = 320
DEFAULT_GRAY_HEIGHT = 180


def _resolve_ffmpeg_bin(explicit: Optional[str] = None) -> str:
    if explicit and Path(explicit).is_file():
        return explicit
    # 优先检查打包内置目录 app/bin/ffmpeg.exe
    here = Path(__file__).resolve()
    for parent in here.parents:
        bundled = parent / "bin" / "ffmpeg.exe"
        if bundled.is_file():
            return str(bundled)
    return shutil.which("ffmpeg") or "ffmpeg"


def extract_gray_frames_from_video(
    video_path: Path,
    *,
    sample_fps: float = DEFAULT_SAMPLE_FPS,
    width: int = DEFAULT_GRAY_WIDTH,
    height: int = DEFAULT_GRAY_HEIGHT,
    ffmpeg_bin: Optional[str] = None,
    timeout_sec: int = 90,
) -> List[bytes]:
    """调用内置 FFmpeg 抽取 8–10fps @ 320x180 轻量灰度帧流（防漏 150–300ms 瞬时弹窗动画）。"""
    exe = _resolve_ffmpeg_bin(ffmpeg_bin)
    vf = f"fps={sample_fps},scale={width}:{height}:flags=fast_bilinear,format=gray"
    cmd = [
        exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=timeout_sec, check=True)
    raw = proc.stdout
    frame_size = width * height
    if frame_size <= 0:
        return []
    count = len(raw) // frame_size
    return [raw[i * frame_size : (i + 1) * frame_size] for i in range(count)]


def extract_gray_frames_from_images(
    image_paths: Sequence[Path],
    *,
    width: int = DEFAULT_GRAY_WIDTH,
    height: int = DEFAULT_GRAY_HEIGHT,
    ffmpeg_bin: Optional[str] = None,
    timeout_sec: int = 30,
) -> List[bytes]:
    """将有序连拍 PNG/JPG 序列统一缩放解码为 320x180 灰度帧，与录屏共用同一热区管道。"""
    exe = _resolve_ffmpeg_bin(ffmpeg_bin)
    frame_size = width * height
    frames: List[bytes] = []
    for img in image_paths:
        cmd = [
            exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(img),
            "-vf",
            f"scale={width}:{height}:flags=fast_bilinear,format=gray",
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout_sec, check=True)
        if len(proc.stdout) >= frame_size:
            frames.append(proc.stdout[:frame_size])
    return frames


def compute_sequence_cache_key(source_hashes: Sequence[str], sample_fps: float = DEFAULT_SAMPLE_FPS) -> str:
    joined = "|".join(str(h) for h in source_hashes) + f"|fps={sample_fps:.2f}"
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def save_perception_cache(vault_root: Path, cache_key: str, analysis: SequenceFrameAnalysis) -> str:
    """将大体积逐帧曲线外置写入 Vault/cache/perception/<sha256>.json（不污染 asset-index.json）。"""
    root = Path(vault_root).resolve()
    rel = f"cache/perception/{cache_key}.json"
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(dest, analysis.to_dict())
    return rel


def load_perception_cache(vault_root: Path, cache_key: str) -> Optional[Dict[str, Any]]:
    path = Path(vault_root).resolve() / "cache" / "perception" / f"{cache_key}.json"
    if not path.is_file():
        return None
    raw = safe_read_json(path, default=None)
    return raw if isinstance(raw, dict) else None


def analyze_video_with_cache(
    vault_root: Path,
    video_path: Path,
    *,
    file_sha256: str,
    sample_fps: float = DEFAULT_SAMPLE_FPS,
    ffmpeg_bin: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """分析 .mp4 实操录屏并命中/落盘外置缓存，返回 (perception_cache_rel, compact_summary)。"""
    cache_key = compute_sequence_cache_key([file_sha256], sample_fps=sample_fps)
    cached = load_perception_cache(vault_root, cache_key)
    if cached is not None:
        rel = f"cache/perception/{cache_key}.json"
        summary = {
            "source_id": cached.get("source_id", file_sha256),
            "source_kind": cached.get("source_kind", "video_clip"),
            "sample_fps": cached.get("sample_fps", sample_fps),
            "duration_sec": cached.get("duration_sec", 0.0),
            "frame_count": cached.get("frame_count", 0),
            "segment_count": len(cached.get("segments") or []),
        }
        return rel, summary

    frames = extract_gray_frames_from_video(video_path, sample_fps=sample_fps, ffmpeg_bin=ffmpeg_bin)
    analysis = analyze_gray_frames(
        frames,
        source_id=file_sha256,
        source_kind="video_clip",
        sample_fps=sample_fps,
    )
    rel = save_perception_cache(vault_root, cache_key, analysis)
    return rel, analysis.to_compact_summary()


def analyze_png_sequence_with_cache(
    vault_root: Path,
    image_paths: Sequence[Path],
    *,
    group_id: str,
    asset_hashes: Sequence[str],
    virtual_fps: float = 2.0,
    ffmpeg_bin: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """分析同功能连拍 PNG 序列并落盘外置缓存，返回 (perception_cache_rel, compact_summary)。"""
    cache_key = compute_sequence_cache_key(asset_hashes, sample_fps=virtual_fps)
    cached = load_perception_cache(vault_root, cache_key)
    if cached is not None:
        rel = f"cache/perception/{cache_key}.json"
        return rel, {
            "source_id": cached.get("source_id", group_id),
            "source_kind": "png_sequence",
            "frame_count": cached.get("frame_count", len(image_paths)),
            "segment_count": len(cached.get("segments") or []),
        }

    frames = extract_gray_frames_from_images(image_paths, ffmpeg_bin=ffmpeg_bin)
    analysis = analyze_gray_frames(
        frames,
        source_id=group_id,
        source_kind="png_sequence",
        sample_fps=virtual_fps,
    )
    rel = save_perception_cache(vault_root, cache_key, analysis)
    return rel, analysis.to_compact_summary()
