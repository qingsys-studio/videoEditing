"""权威字幕有效性检查与高颜值 ASS 字幕物化（支持全部花样、自定义字号与入场特效）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional
import json
import re

from engine.renderers.subtitle_slicer import resolve_subtitle_spec_dict
from engine.contracts.subtitle_styles import resolve_subtitle_style_for_paradigm
from engine.storage.atomic_io import atomic_write_text


def _has_valid_canonical_subtitles(canonical_path: Path) -> bool:
    if not canonical_path.is_file():
        return False
    try:
        doc = json.loads(canonical_path.read_text(encoding="utf-8"))
        status = str(((doc.get("meta") or {}).get("status")) or "OK").upper()
        cues = doc.get("cues") or []
        return status not in ("ERROR", "FAILED") and isinstance(cues, list) and len(cues) > 0
    except Exception:  # noqa: BLE001
        return False


def _hex_to_ass_color(hex_str: str, alpha_hex: str = "00") -> str:
    """将 #RRGGBB 或 rgba(...) 转为 ASS &HAABBGGRR 格式。"""
    s = str(hex_str or "").strip()
    if s.lower() == "transparent" or not s:
        return "&HFF000000"
    m_rgba = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)", s)
    if m_rgba:
        r, g, b = int(m_rgba.group(1)), int(m_rgba.group(2)), int(m_rgba.group(3))
        a_f = float(m_rgba.group(4)) if m_rgba.group(4) is not None else 1.0
        a_byte = max(0, min(255, int(round((1.0 - a_f) * 255))))
        return f"&H{a_byte:02X}{b:02X}{g:02X}{r:02X}"
    h = s.lstrip("#")
    if len(h) == 6:
        r, g, b = h[0:2], h[2:4], h[4:6]
        return f"&H{alpha_hex}{b.upper()}{g.upper()}{r.upper()}"
    return "&H00FFFFFF"


def _fmt_ass_time(sec: float) -> str:
    s = max(0.0, float(sec))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    rem = s % 60.0
    cs = int(round((rem - int(rem)) * 100))
    sec_i = int(rem)
    if cs >= 100:
        cs = 0
        sec_i += 1
    return f"{h}:{m:02d}:{sec_i:02d}.{cs:02d}"


def _effect_ass_tag(effect: str, accent_ass: str) -> str:
    eff = (effect or "spring_pop").strip().lower()
    if eff == "fade_blur":
        return r"{\fad(240,180)\blur4\t(0,260,\blur0)}"
    if eff == "neon_pulse":
        return rf"{{\fad(160,140)\bord3\blur3\3c{accent_ass}}}"
    if eff == "comic_slam":
        return r"{\fscx128\fscy82\frz-2\t(0,180,\fscx100\fscy100\frz0)}"
    if eff == "glitch_rgb":
        return r"{\fscx108\t(0,80,\fscx96)\t(80,150,\fscx100)\fad(80,120)}"
    if eff == "wave_bounce":
        return r"{\fscx90\fscy115\t(0,180,\fscx100\fscy100)\fad(120,120)}"
    return r"{\fscx92\fscy92\t(0,160,\fscx100\fscy100)\fad(120,120)}"


def _materialize_ass_file(
    canonical_path: Path,
    ass_out: Path,
    workflow_root: Path,
    *,
    brief: Optional[Dict[str, Any]] = None,
    width: int = 1920,
    height: int = 1080,
) -> Path:
    """根据用户选定的字幕花样、字号与动态特效直接生成高质量 ASS 字幕文件。"""
    doc = json.loads(canonical_path.read_text(encoding="utf-8"))
    cues = doc.get("cues") or []
    delivery = (brief or {}).get("delivery") or {}
    req_style = str(delivery.get("subtitle_style") or "auto").strip()
    style_id = resolve_subtitle_style_for_paradigm("", req_style)
    spec = resolve_subtitle_spec_dict(style_id, workflow_root=workflow_root)

    req_fs = delivery.get("subtitle_font_size")
    base_fs = int(req_fs) if (req_fs is not None and int(req_fs) > 0) else int(spec.get("font_size") or 48)
    # 针对 1080p 基准自适应缩放字号
    scaled_fs = max(24, min(110, int(round(base_fs * (min(width, height) / 1080.0)))))

    req_eff = str(delivery.get("subtitle_effect") or "auto").strip().lower()
    effect = str(spec.get("effect") or spec.get("animation") or "spring_pop") if (not req_eff or req_eff == "auto") else req_eff

    font_name = str(spec.get("font_family") or "Microsoft YaHei")
    primary_c = _hex_to_ass_color(str(spec.get("text_color") or "#FFFFFF"))
    accent_c = _hex_to_ass_color(str(spec.get("accent_color") or "#38BDF8"))
    outline_c = _hex_to_ass_color(str(spec.get("stroke_color") or "#090D16"))
    bg_raw = str(spec.get("bg_color") or "transparent").strip()
    has_box = bg_raw.lower() != "transparent" and bool(bg_raw)
    border_style = 3 if has_box else 1
    back_c = _hex_to_ass_color(bg_raw) if has_box else "&H64000000"
    outline_w = max(2, int(spec.get("stroke_width") or 2)) if not has_box else 8
    bold = -1 if int(spec.get("font_weight") or 700) >= 700 else 0
    pos = str(spec.get("position") or "bottom").lower()
    alignment = 8 if pos == "top" else (5 if pos == "center" else 2)
    margin_v = int(round(height * (0.14 if pos == "lower_third" else 0.068)))
    fx_tag = _effect_ass_tag(effect, accent_c)

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{font_name},{scaled_fs},{primary_c},{accent_c},{outline_c},{back_c},{bold},0,0,0,100,100,1,0,{border_style},{outline_w},1,{alignment},48,48,{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    for c in cues:
        if not isinstance(c, dict):
            continue
        st = float(c.get("start") if c.get("start") is not None else (c.get("start_sec") or 0.0))
        ed = float(c.get("end") if c.get("end") is not None else (c.get("end_sec") or 0.0))
        txt = str(c.get("text") or "").replace("\r", "").replace("\n", r"\N").strip()
        if not txt or ed <= st:
            continue
        lines.append(f"Dialogue: 0,{_fmt_ass_time(st)},{_fmt_ass_time(ed)},Default,,0,0,0,,{fx_tag}{txt}")

    atomic_write_text(ass_out, "\n".join(lines) + "\n")
    return ass_out
