"""MotionStudio 单镜 SHA256 增量缓存键计算器。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional
import hashlib
import json

from engine.storage.atomic_io import sha256_file


def _collect_ref_hashes(obj: Any, media_input: Optional[Path]) -> Dict[str, str]:
    hashes: Dict[str, str] = {}

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for it in node:
                _walk(it)
        elif isinstance(node, str) and 0 < len(node.strip()) <= 260 and "\n" not in node:
            val = node.strip()
            p = Path(val)
            cands = [p] if p.is_absolute() else ([media_input / val] if media_input else [])
            for c in cands:
                if c.is_file():
                    dig = sha256_file(c)
                    if dig:
                        hashes[val] = dig
                    break

    _walk(obj)
    return dict(sorted(hashes.items()))


def compute_motion_cache_key(
    motion_spec: Dict[str, Any],
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    media_input: Optional[Path],
    renderer_id: str,
) -> str:
    payload = {
        "schema": 2,
        "renderer_id": renderer_id,
        "width": int(width),
        "height": int(height),
        "fps": round(float(fps), 3),
        "duration_sec": round(float(duration_sec), 3),
        "motion_spec": motion_spec,
        "referenced_files_sha256": _collect_ref_hashes(motion_spec.get("props") or {}, media_input),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
