"""叙事剪辑风格包（L2 Styles）服务：浏览、在线编辑（含 YAML 校验）与 ZIP 导入导出。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import base64
import io
import re
import zipfile

import yaml

from engine.storage.atomic_io import atomic_write_text, safe_read_yaml
from engine.style_registry import discover_styles, resolve_style


def list_narrative_cards(workflow_root: Path, workspace_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """列出全部可用 L2 叙事剪辑风格包摘要。"""
    cards: List[Dict[str, Any]] = []
    for st in discover_styles(workspace_root=workspace_root, workflow_root=workflow_root):
        skill_md = st.skill_md_path.read_text(encoding="utf-8", errors="replace") if st.skill_md_path.is_file() else ""
        profile = safe_read_yaml(st.style_profile_path, default={}) if st.style_profile_path.is_file() else {}
        if not isinstance(profile, dict):
            profile = {}
        cards.append(
            {
                "style_id": st.style_id,
                "display_name": st.display_name,
                "source_kind": st.source_kind,
                "aesthetic_coordinates": profile.get("aesthetic_coordinates") or {},
                "skill_markdown": skill_md[:3000],
                "skill_md": skill_md[:3000],
            }
        )
    return cards


def list_narrative_style_files(
    workflow_root: Path,
    style_id: str,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """列出叙事风格目录下的 SKILL.md / *.yaml / references/*.md 文件及正文。"""
    st = resolve_style(style_id=style_id, workspace_root=workspace_root, workflow_root=workflow_root)
    root = st.root_dir.resolve()
    files: List[Dict[str, Any]] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() not in (".md", ".yaml", ".yml", ".json", ".txt"):
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        files.append(
            {
                "rel_path": rel,
                "name": p.name,
                "content": p.read_text(encoding="utf-8", errors="replace"),
                "size_bytes": p.stat().st_size,
            }
        )
    return {
        "style_id": st.style_id,
        "display_name": st.display_name,
        "root_dir": str(root),
        "files": files,
    }


def save_narrative_style_file(
    workflow_root: Path,
    style_id: str,
    rel_path: str,
    content: str,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """在线保存叙事风格包内文本文件（YAML 强制语法校验，统一经 atomic_io 落盘）。"""
    st = resolve_style(style_id=style_id, workspace_root=workspace_root, workflow_root=workflow_root)
    root = st.root_dir.resolve()
    clean_rel = rel_path.replace("\\", "/").strip().lstrip("/")
    if not clean_rel or ".." in clean_rel.split("/"):
        raise ValueError("非法的文件相对路径")
    target = (root / clean_rel).resolve()
    target.relative_to(root)

    if target.suffix.lower() in (".yaml", ".yml"):
        try:
            yaml.safe_load(content)
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML 语法校验失败，已拦截保存: {exc}") from exc

    atomic_write_text(target, content)
    return {"saved": True, "style_id": st.style_id, "rel_path": clean_rel}


def export_narrative_style_zip(
    workflow_root: Path,
    style_id: str,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """将完整 L2 叙事剪辑风格目录打包为 Base64 ZIP。"""
    st = resolve_style(style_id=style_id, workspace_root=workspace_root, workflow_root=workflow_root)
    root = st.root_dir.resolve()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                rel = str(p.relative_to(root)).replace("\\", "/")
                zf.write(p, arcname=f"{st.style_id}/{rel}")
    return {
        "style_id": st.style_id,
        "filename": f"{st.style_id}-style.zip",
        "content_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
    }


def import_narrative_style_zip(workflow_root: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    """导入 Base64 ZIP 格式的 L2 叙事风格包并解压至 styles/<style_id>/。"""
    b64 = str(payload.get("content_base64") or "").strip()
    if not b64:
        raise ValueError("缺少 ZIP 文件内容 (content_base64)")
    raw_bytes = base64.b64decode(b64)
    buf = io.BytesIO(raw_bytes)
    with zipfile.ZipFile(buf, "r") as zf:
        names = [n for n in zf.namelist() if n and not n.endswith("/")]
        if not names:
            raise ValueError("ZIP 包内无任何文件")
        has_skill_md = any(Path(n).name == "SKILL.md" for n in names)
        if not has_skill_md:
            raise ValueError("无效的叙事风格包：缺少 SKILL.md")

        raw_id = str(payload.get("style_id") or "").strip().lower()
        first_parts = [n.replace("\\", "/").split("/")[0] for n in names]
        strip_prefix = ""
        if len(set(first_parts)) == 1 and "/" in names[0].replace("\\", "/"):
            strip_prefix = first_parts[0] + "/"
            if not raw_id:
                raw_id = first_parts[0].lower()
        if not raw_id:
            raw_id = "custom-narrative-style"
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,48}", raw_id):
            raise ValueError(f"非法的风格 ID: {raw_id}")

        target_dir = (workflow_root / "styles" / raw_id).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        for orig_name in names:
            norm = orig_name.replace("\\", "/")
            rel = norm[len(strip_prefix) :] if (strip_prefix and norm.startswith(strip_prefix)) else norm
            if not rel or ".." in rel.split("/"):
                continue
            dest = (target_dir / rel).resolve()
            dest.relative_to(target_dir)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(orig_name))

    return {"imported": True, "style_id": raw_id}
