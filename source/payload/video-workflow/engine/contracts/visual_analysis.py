"""多模态视觉解构契约（VisualAssetAnalysis）：标准描述画面语义、底色明暗、布局结构与 ROI 焦点坐标。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import json
import re


SURFACE_TONES = ("light_white", "dark_obsidian", "photo_natural", "mixed")
LAYOUT_PATTERNS = ("left_2d_right_3d", "single_focus", "dashboard", "poster", "split_compare")


VISUAL_ANALYSIS_PROMPT = (
    "你是专业电影美术指导与视觉解构师。请仔细观察这张图片，严格仅输出一个合法 JSON 对象（不要 Markdown 代码块、不要多余说明），包含以下字段：\n"
    "{\n"
    '  "semantic_summary": "50~90字中文精准描述：画面主体是什么产品/界面/物体、具体视觉细节与关键文字",\n'
    '  "surface_tone": "light_white | dark_obsidian | photo_natural | mixed（若页面大部分为白色/浅灰背景请填 light_white）",\n'
    '  "layout_pattern": "left_2d_right_3d | single_focus | dashboard | poster | split_compare（若左侧为2D平面图右侧为3D立体预览请填 left_2d_right_3d）",\n'
    '  "roi_boxes": [\n'
    '    {"id": "roi_main", "role": "hero_subject | before_2d_input | after_3d_output | ui_control", "label": "简短中文标签", "box": [x, y, w, h]}\n'
    "  ],\n"
    '  "dominant_palette": ["#RRGGBB", "#RRGGBB", "#RRGGBB"]\n'
    "}\n"
    "注意：box 为相对整图宽高的归一化坐标 [x, y, w, h]（均在 0.0~1.0 之间），务必紧密框住真正有视觉信息的主体区域，剔除浏览器地址栏、空白留白边与无关菜单。"
)


@dataclass
class ROIBox:
    """归一化视觉焦点框（剔除空白边与浏览器壳）。"""

    id: str
    role: str
    label: str
    box: Tuple[float, float, float, float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "label": self.label,
            "box": [round(v, 4) for v in self.box],
        }


@dataclass
class VisualAssetAnalysis:
    """单张图片或视频关键帧的结构化视觉分析结果。"""

    semantic_summary: str
    surface_tone: str = "mixed"
    layout_pattern: str = "single_focus"
    roi_boxes: List[ROIBox] = field(default_factory=list)
    dominant_palette: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "semantic_summary": self.semantic_summary,
            "surface_tone": self.surface_tone,
            "layout_pattern": self.layout_pattern,
            "roi_boxes": [r.to_dict() for r in self.roi_boxes],
            "dominant_palette": list(self.dominant_palette[:5]),
        }


def _clamp01(val: Any, default: float) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, f))


def _sanitize_box(raw_box: Any) -> Optional[Tuple[float, float, float, float]]:
    if not isinstance(raw_box, (list, tuple)) or len(raw_box) < 4:
        return None
    x = _clamp01(raw_box[0], 0.1)
    y = _clamp01(raw_box[1], 0.1)
    w = _clamp01(raw_box[2], 0.6)
    h = _clamp01(raw_box[3], 0.6)
    if w < 0.06 or h < 0.06:
        return None
    w = min(w, 1.0 - x)
    h = min(h, 1.0 - y)
    if w < 0.06 or h < 0.06:
        return None
    return (x, y, w, h)


def parse_visual_analysis_json(raw_text: str) -> VisualAssetAnalysis:
    """容错解析视觉模型返回的 JSON；若模型返回纯文本描述也平滑封装。"""
    text = str(raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    obj: Optional[Dict[str, Any]] = None
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m:
        try:
            loaded = json.loads(m.group(0))
            if isinstance(loaded, dict):
                obj = loaded
        except Exception:  # noqa: BLE001
            obj = None

    if not obj:
        summary = cleaned[:260] if cleaned else "画面内容待进一步标注"
        tone = "light_white" if any(k in summary for k in ("白底", "白色背景", "网页", "编辑器", "界面")) else "mixed"
        return VisualAssetAnalysis(semantic_summary=summary, surface_tone=tone, layout_pattern="single_focus")

    summary = str(obj.get("semantic_summary") or obj.get("description") or cleaned[:220]).strip()
    tone = str(obj.get("surface_tone") or "mixed").strip().lower()
    if tone not in SURFACE_TONES:
        tone = "mixed"
    layout = str(obj.get("layout_pattern") or "single_focus").strip().lower()
    if layout not in LAYOUT_PATTERNS:
        layout = "single_focus"

    rois: List[ROIBox] = []
    for idx, raw_roi in enumerate(obj.get("roi_boxes") or []):
        if not isinstance(raw_roi, dict):
            continue
        box = _sanitize_box(raw_roi.get("box"))
        if box is None:
            continue
        rois.append(
            ROIBox(
                id=str(raw_roi.get("id") or f"roi_{idx + 1}").strip(),
                role=str(raw_roi.get("role") or "hero_subject").strip(),
                label=str(raw_roi.get("label") or f"焦点{idx + 1}").strip()[:24],
                box=box,
            )
        )

    palette = [
        str(c).strip()
        for c in (obj.get("dominant_palette") or [])
        if isinstance(c, str) and re.match(r"^#[0-9a-fA-F]{6}$", c.strip())
    ]
    return VisualAssetAnalysis(
        semantic_summary=summary,
        surface_tone=tone,
        layout_pattern=layout,
        roi_boxes=rois[:4],
        dominant_palette=palette[:5],
    )
