"""L2 音频层：TTSManifest 强指纹落盘与校验，彻底杜绝跨 Run 读取残留旧音频。"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple
import hashlib

from engine.contracts.audio_models import TTSManifest
from engine.contracts.run_models import utc_now_iso
from engine.storage.atomic_io import atomic_write_json, safe_read_json


def compute_text_sha256(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def save_tts_manifest(run_dir: Path, manifest: TTSManifest) -> Path:
    if not manifest.created_at:
        manifest.created_at = utc_now_iso()
    path = Path(run_dir).resolve() / "tts-manifest.json"
    atomic_write_json(path, manifest.to_dict())
    return path


def verify_tts_manifest(
    run_dir: Path,
    *,
    expected_run_id: str,
    expected_spec_sha256: str,
    expected_text_sha256: str,
) -> Tuple[bool, str]:
    """校验当前 Run 下的 tts-manifest.json 指纹与音频文件是否严格匹配。"""
    path = Path(run_dir).resolve() / "tts-manifest.json"
    if not path.is_file():
        return False, f"缺少 tts-manifest.json: {path}"
    raw = safe_read_json(path, default=None)
    if not isinstance(raw, dict):
        return False, "tts-manifest.json 格式损坏"

    if str(raw.get("run_id") or "") != expected_run_id:
        return False, f"run_id 不匹配: manifest={raw.get('run_id')} != expected={expected_run_id}"
    if expected_spec_sha256 and str(raw.get("world_spec_sha256") or "") != expected_spec_sha256:
        return False, "world_spec_sha256 指纹已过期，禁止复用旧音频"
    if expected_text_sha256 and str(raw.get("narration_text_sha256") or "") != expected_text_sha256:
        return False, "narration_text_sha256 口播文本已变更，禁止复用旧音频"

    wav_raw = str(raw.get("narration_wav_path") or "").strip()
    if not wav_raw or not Path(wav_raw).is_file():
        return False, f"manifest 绑定的音频文件不存在: {wav_raw}"
    return True, "OK"
