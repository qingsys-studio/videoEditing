"""全品类统一资产包打包/解包服务（ClipForge Asset Package v1）。

支持全部 7 类资产（visual_block / subtitle_style / audio_bgm / audio_voice /
fx_style / narrative_style / three_vault）的统一导出（.cfasset.json / .cfasset.zip）
与统一导入（兼容标准包、历史包与裸素材文件）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import base64
import io
import json
import zipfile

from engine.contracts.asset_package import (
    ASSET_TYPE_LABELS,
    build_asset_envelope,
    sanitize_asset_id,
    validate_asset_envelope,
)
from engine.contracts.paradigm_registry import list_visual_paradigms
from engine.contracts.subtitle_styles import list_subtitle_styles
from engine.skills.fx_registry import export_fx_style, import_fx_style
from engine.skills.music_library import list_all_music_tracks
from engine.skills.narrative_registry import export_narrative_style_zip, import_narrative_style_zip
from engine.skills.three_vault import get_vault_root, import_vault_asset, list_vault_items
from engine.skills.voice_library import BUILTIN_VOICE_PRESETS, list_local_voice_files
from engine.storage.atomic_io import atomic_write_json, safe_read_json


def _custom_assets_dir(workflow_root: Path, category: str) -> Path:
    d = workflow_root / "runtime" / "custom-assets" / category
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_custom_assets(workflow_root: Path, category: str) -> List[Dict[str, Any]]:
    """读取用户导入的自定义资产（visual_blocks / subtitle_styles / voice_presets）。"""
    base = workflow_root / "runtime" / "custom-assets" / category
    if not base.is_dir():
        return []
    out: List[Dict[str, Any]] = []
    for f in sorted(base.glob("*.json")):
        doc = safe_read_json(f, default=None)
        if isinstance(doc, dict):
            doc["is_custom"] = True
            out.append(doc)
    return out


def _pack_json_result(envelope: Dict[str, Any]) -> Dict[str, Any]:
    raw = json.dumps(envelope, ensure_ascii=False, indent=2).encode("utf-8")
    return {
        "ok": True,
        "format": "json",
        "filename": f"{envelope['asset_type']}-{envelope['id']}.cfasset.json",
        "content_base64": base64.b64encode(raw).decode("ascii"),
        "envelope": envelope,
    }


def _pack_zip_result(envelope: Dict[str, Any], attachments: List[Tuple[str, bytes]]) -> Dict[str, Any]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(envelope, ensure_ascii=False, indent=2))
        for arcname, data in attachments:
            zf.writestr(arcname, data)
    return {
        "ok": True,
        "format": "zip",
        "filename": f"{envelope['asset_type']}-{envelope['id']}.cfasset.zip",
        "content_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
        "envelope": envelope,
    }


def export_asset_package(
    workflow_root: Path,
    asset_type: str,
    asset_id: str,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """将任意类型的资产导出为标准 ClipForge Asset Package v1。"""
    aid = str(asset_id or "").strip()
    if not aid:
        raise ValueError("缺少 asset_id")

    if asset_type == "visual_block":
        all_items = list_visual_paradigms() + list_custom_assets(workflow_root, "visual_blocks")
        found = next((x for x in all_items if x.get("paradigm_id") == aid), None)
        if not found:
            raise FileNotFoundError(f"未找到画面积木: {aid}")
        env = build_asset_envelope(
            asset_type="visual_block",
            asset_id=aid,
            name=str(found.get("display_name") or aid),
            description=str(found.get("summary") or ""),
            tags=list(found.get("best_for") or []),
            payload=found,
        )
        return _pack_json_result(env)

    if asset_type == "subtitle_style":
        all_items = list_subtitle_styles() + list_custom_assets(workflow_root, "subtitle_styles")
        found = next((x for x in all_items if x.get("style_id") == aid), None)
        if not found:
            raise FileNotFoundError(f"未找到动效字幕皮肤: {aid}")
        env = build_asset_envelope(
            asset_type="subtitle_style",
            asset_id=aid,
            name=str(found.get("display_name") or aid),
            description=str(found.get("summary") or ""),
            tags=list(found.get("best_for") or []),
            payload=found,
        )
        return _pack_json_result(env)

    if asset_type == "fx_style":
        fx_pkg = export_fx_style(workflow_root, aid)
        env = build_asset_envelope(
            asset_type="fx_style",
            asset_id=str(fx_pkg.get("id") or aid),
            name=str(fx_pkg.get("display_name") or aid),
            description=str(fx_pkg.get("summary") or ""),
            tags=list(fx_pkg.get("domain_tags") or []),
            payload=fx_pkg,
        )
        return _pack_json_result(env)

    if asset_type == "narrative_style":
        zip_info = export_narrative_style_zip(workflow_root, aid, workspace_root=workspace_root)
        raw_zip = base64.b64decode(zip_info["content_base64"])
        attachments: List[Tuple[str, bytes]] = []
        files_meta: List[Dict[str, str]] = []
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            for name in zf.namelist():
                if not name.endswith("/"):
                    arc = f"assets/{name}"
                    attachments.append((arc, zf.read(name)))
                    files_meta.append({"role": "narrative_file", "path": arc})
        env = build_asset_envelope(
            asset_type="narrative_style",
            asset_id=aid,
            name=aid,
            description="L2 叙事剪辑风格完整目录包",
            payload={"style_id": aid},
            files=files_meta,
        )
        return _pack_zip_result(env, attachments)

    if asset_type == "audio_bgm":
        tracks = list_all_music_tracks(workflow_root, workspace_root=workspace_root)
        found = next((t for t in tracks if t.get("track_id") == aid or Path(t.get("file_path", "")).name == aid), None)
        if not found:
            raise FileNotFoundError(f"未找到背景配乐: {aid}")
        fp = Path(str(found["file_path"]))
        if not fp.is_file():
            raise FileNotFoundError(f"配乐文件不存在: {fp}")
        arc = f"assets/{fp.name}"
        payload = {k: v for k, v in found.items() if k not in ("file_path", "stream_url")}
        env = build_asset_envelope(
            asset_type="audio_bgm",
            asset_id=str(found.get("track_id") or fp.stem),
            name=str(found.get("title") or fp.stem),
            description=f"Mood: {found.get('mood', '')} | BPM: {found.get('bpm', 0)}",
            tags=list(found.get("tags") or []),
            payload=payload,
            files=[{"role": "audio", "path": arc}],
        )
        return _pack_zip_result(env, [(arc, fp.read_bytes())])

    if asset_type == "audio_voice":
        preset = next((v for v in (BUILTIN_VOICE_PRESETS + list_custom_assets(workflow_root, "voice_presets")) if v.get("id") == aid), None)
        if preset:
            env = build_asset_envelope(
                asset_type="audio_voice",
                asset_id=aid,
                name=str(preset.get("label") or aid),
                description=str(preset.get("style") or ""),
                payload={"kind": "preset", **preset},
            )
            return _pack_json_result(env)
        local_files = list_local_voice_files(workflow_root, workspace_root=workspace_root)
        vf = next((v for v in local_files if v.get("id") == aid or v.get("name") == aid), None)
        if not vf:
            raise FileNotFoundError(f"未找到配音资产: {aid}")
        fp = Path(str(vf["file_path"]))
        arc = f"assets/{fp.name}"
        env = build_asset_envelope(
            asset_type="audio_voice",
            asset_id=sanitize_asset_id(fp.stem),
            name=fp.stem,
            description="本地配音 / 真人干声音频",
            payload={"kind": "audio_file", "filename": fp.name},
            files=[{"role": "audio", "path": arc}],
        )
        return _pack_zip_result(env, [(arc, fp.read_bytes())])

    if asset_type == "three_vault":
        items = list_vault_items(workflow_root)
        found = next((x for x in items if (x.get("item_id") or x.get("id")) == aid), None)
        if not found:
            raise FileNotFoundError(f"未找到 3D 灵感仓库项: {aid}")
        attachments = []
        files_meta = []
        asset_path = Path(str(found.get("asset_path") or found.get("source_file") or ""))
        if asset_path.is_file():
            arc = f"assets/{asset_path.name}"
            attachments.append((arc, asset_path.read_bytes()))
            files_meta.append({"role": str(found.get("kind") or "source"), "path": arc})
        payload = {k: v for k, v in found.items() if k != "asset_path"}
        env = build_asset_envelope(
            asset_type="three_vault",
            asset_id=aid,
            name=str(found.get("title") or aid),
            description=str(found.get("summary") or ""),
            tags=list(found.get("tags") or []),
            payload=payload,
            files=files_meta,
        )
        return _pack_zip_result(env, attachments) if attachments else _pack_json_result(env)

    raise ValueError(f"不支持导出的资产类型: {asset_type}")


def _apply_envelope_import(
    workflow_root: Path,
    envelope: Dict[str, Any],
    attachments: Dict[str, bytes],
) -> Dict[str, Any]:
    ok, errs = validate_asset_envelope(envelope)
    if not ok:
        raise ValueError("资产包校验失败: " + "; ".join(errs))

    atype = str(envelope["asset_type"])
    aid = sanitize_asset_id(str(envelope["id"]))
    name = str(envelope["name"])
    payload = dict(envelope.get("payload") or {})

    if atype == "visual_block":
        payload["paradigm_id"] = aid
        payload.setdefault("display_name", name)
        payload.setdefault("render_pipeline", "custom_2d")
        payload.setdefault("protect_sharpness", True)
        payload.setdefault("summary", str(envelope.get("description") or ""))
        payload.setdefault("best_for", list(envelope.get("tags") or []))
        atomic_write_json(_custom_assets_dir(workflow_root, "visual_blocks") / f"{aid}.json", payload)
    elif atype == "subtitle_style":
        payload["style_id"] = aid
        payload.setdefault("display_name", name)
        payload.setdefault("summary", str(envelope.get("description") or ""))
        payload.setdefault("animation", "spring_pop")
        atomic_write_json(_custom_assets_dir(workflow_root, "subtitle_styles") / f"{aid}.json", payload)
    elif atype == "fx_style":
        payload.setdefault("id", aid)
        payload.setdefault("display_name", name)
        import_fx_style(workflow_root, {"package": payload})
    elif atype == "narrative_style":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel, data in attachments.items():
                clean = rel[len("assets/") :] if rel.startswith("assets/") else rel
                zf.writestr(clean, data)
        import_narrative_style_zip(
            workflow_root,
            {"style_id": aid, "content_base64": base64.b64encode(buf.getvalue()).decode("ascii")},
        )
    elif atype == "audio_bgm":
        if not attachments:
            raise ValueError("audio_bgm 资产包缺少音频附件")
        arc, raw = next(iter(attachments.items()))
        dest_dir = workflow_root / "runtime" / "music" / "custom"
        dest_dir.mkdir(parents=True, exist_ok=True)
        fname = Path(arc).name or f"{aid}.mp3"
        (dest_dir / fname).write_bytes(raw)
    elif atype == "audio_voice":
        if attachments:
            arc, raw = next(iter(attachments.items()))
            dest_dir = workflow_root / "runtime" / "voices" / "custom"
            dest_dir.mkdir(parents=True, exist_ok=True)
            fname = Path(arc).name or f"{aid}.wav"
            (dest_dir / fname).write_bytes(raw)
        else:
            payload["id"] = aid
            payload.setdefault("label", name)
            payload.setdefault("style", str(envelope.get("description") or "自定义音色"))
            atomic_write_json(_custom_assets_dir(workflow_root, "voice_presets") / f"{aid}.json", payload)
    elif atype == "three_vault":
        if attachments:
            arc, raw = next(iter(attachments.items()))
            import_vault_asset(
                workflow_root,
                title=name,
                filename=Path(arc).name,
                raw_bytes=raw,
                notes=str(envelope.get("description") or ""),
            )
        else:
            item_id = f"vault_{aid}"
            vdir = get_vault_root(workflow_root) / item_id
            vdir.mkdir(parents=True, exist_ok=True)
            meta = dict(payload)
            meta["item_id"] = item_id
            meta["title"] = name
            meta["source"] = "user_imported"
            atomic_write_json(vdir / "meta.json", meta)

    label = ASSET_TYPE_LABELS.get(atype, atype)
    return {"ok": True, "asset_type": atype, "asset_id": aid, "name": name, "message": f"已导入【{label}】{name}"}


def import_asset_package(
    workflow_root: Path,
    *,
    filename: str,
    content_base64: str,
    asset_type_hint: str = "",
) -> Dict[str, Any]:
    """统一导入 .cfasset.json / .cfasset.zip / 旧格式包 / 裸音频或 3D 文件。"""
    raw = base64.b64decode(str(content_base64 or "").strip())
    fname = Path(filename or "asset.cfasset.json").name
    ext = Path(fname).suffix.lower()

    if ext == ".zip":
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            names = [n for n in zf.namelist() if n and not n.endswith("/")]
            if "manifest.json" in names:
                env = json.loads(zf.read("manifest.json").decode("utf-8"))
                attachments = {n: zf.read(n) for n in names if n != "manifest.json"}
                return _apply_envelope_import(workflow_root, env, attachments)
            if any(Path(n).name == "SKILL.md" for n in names):
                res = import_narrative_style_zip(workflow_root, {"content_base64": content_base64})
                return {"ok": True, "asset_type": "narrative_style", "asset_id": res["style_id"], "name": res["style_id"], "message": f"已导入【节奏与讲法】{res['style_id']}"}
            item = import_vault_asset(workflow_root, title=Path(fname).stem, filename=fname, raw_bytes=raw)
            vid = str(item.get("item_id") or item.get("id") or "")
            return {"ok": True, "asset_type": "three_vault", "asset_id": vid, "name": item["title"], "message": f"已导入【3D 灵感与模型】{item['title']}"}

    if ext == ".json":
        doc = json.loads(raw.decode("utf-8"))
        if isinstance(doc, dict) and doc.get("schema_version") and doc.get("asset_type"):
            return _apply_envelope_import(workflow_root, doc, {})
        if isinstance(doc, dict) and (doc.get("schema") == "fx_skill_package_v1" or "preset" in doc):
            res = import_fx_style(workflow_root, {"package": doc})
            sid = str(res.get("id") or doc.get("id") or Path(fname).stem)
            return {"ok": True, "asset_type": "fx_style", "asset_id": sid, "name": str(doc.get("display_name") or sid), "message": f"已导入【色调与氛围】{sid}"}
        raise ValueError("无法识别的 JSON 资产格式，请使用标准 .cfasset.json 包")

    if ext in {".mp3", ".wav", ".m4a", ".flac", ".ogg"}:
        target_type = "audio_voice" if asset_type_hint == "audio_voice" else "audio_bgm"
        env = build_asset_envelope(
            asset_type=target_type,
            asset_id=Path(fname).stem,
            name=Path(fname).stem,
            payload={"filename": fname},
            files=[{"role": "audio", "path": f"assets/{fname}"}],
        )
        return _apply_envelope_import(workflow_root, env, {f"assets/{fname}": raw})

    if ext in {".glb", ".gltf", ".hdr", ".exr", ".tsx", ".ts", ".js", ".jsx", ".glsl", ".frag", ".vert"}:
        item = import_vault_asset(workflow_root, title=Path(fname).stem, filename=fname, raw_bytes=raw)
        vid = str(item.get("item_id") or item.get("id") or "")
        return {"ok": True, "asset_type": "three_vault", "asset_id": vid, "name": item["title"], "message": f"已导入【3D 灵感与模型】{item['title']}"}

    raise ValueError(f"不支持直接导入该文件格式: {ext}")
