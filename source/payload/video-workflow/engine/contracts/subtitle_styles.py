"""可插拔动效字幕皮肤与特效注册表（10 套花样 + 8 种动态特效，零业务依赖）。

统一字幕资产包数据格式（ClipForge Asset Package v1 · asset_type="subtitle_style"）：
- 视觉花样：font_family, font_size, font_weight, text_color, accent_color, stroke_color, stroke_width, bg_color, border_radius, position
- 动态特效：effect（8 种可选特效，支持单套预设自带或全局覆盖）
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple


SUBTITLE_EFFECTS: Tuple[Dict[str, str], ...] = (
    {"effect_id": "auto", "label": "跟随花样预设", "summary": "自动使用当前字幕花样绑定的默认入场与动态特效"},
    {"effect_id": "spring_pop", "label": "弹簧微弹", "summary": "物理弹簧弹性入场，干脆利落不拖泥带水"},
    {"effect_id": "word_karaoke", "label": "逐词卡点高亮", "summary": "按词级时间轴逐字放大高亮变色，节奏感拉满"},
    {"effect_id": "typewriter", "label": "机械打字机", "summary": "带闪烁光标的逐字敲击显影，适合科技与极客"},
    {"effect_id": "neon_pulse", "label": "霓虹呼吸脉冲", "summary": "多层霓虹光晕随节拍呼吸闪烁，赛博氛围极强"},
    {"effect_id": "glitch_rgb", "label": "RGB 色差故障", "summary": "红青双通道瞬态错位抖动入场，高能视觉冲击"},
    {"effect_id": "wave_bounce", "label": "果冻波浪跳动", "summary": "每个字符沿正弦波依次弹性起伏，元气活泼"},
    {"effect_id": "comic_slam", "label": "漫画挤压砸落", "summary": "夸张横向挤压拉伸 + 倾斜冲击，适合二次元吐槽"},
    {"effect_id": "fade_blur", "label": "电影柔焦渐现", "summary": "从高斯微虚焦平滑聚焦清晰，高级品牌与电影质感"},
)

VALID_SUBTITLE_EFFECT_IDS = frozenset(e["effect_id"] for e in SUBTITLE_EFFECTS)


@dataclass(frozen=True)
class SubtitleStyleSpec:
    """单个动效字幕花样的完整标准数据格式（直接作为 .cfasset.json payload）。"""

    style_id: str
    display_name: str
    summary: str
    animation: str
    effect: str
    font_family: str
    font_size: int
    font_weight: int
    text_color: str
    accent_color: str
    stroke_color: str
    stroke_width: int
    bg_color: str
    border_radius: int
    position: str  # "bottom" | "lower_third" | "center" | "top"
    preview_bg: str
    best_for: Tuple[str, ...]

    def to_dict(self) -> Dict[str, object]:
        data = asdict(self)
        data["best_for"] = list(self.best_for)
        return data


SUBTITLE_STYLES: Tuple[SubtitleStyleSpec, ...] = (
    SubtitleStyleSpec(
        style_id="modern_outline",
        display_name="现代自媒体 · 锐利黑边",
        summary="经典高对比白字粗黑描边 + 柔和阴影 + 弹簧微弹入场，适配绝大多数横竖屏口播与科普。",
        animation="spring_pop",
        effect="spring_pop",
        font_family="Microsoft YaHei",
        font_size=48,
        font_weight=800,
        text_color="#FFFFFF",
        accent_color="#FACC15",
        stroke_color="#090D16",
        stroke_width=3,
        bg_color="transparent",
        border_radius=0,
        position="bottom",
        preview_bg="#1E293B",
        best_for=("通用自媒体", "知识科普", "产品讲解", "实拍混剪"),
    ),
    SubtitleStyleSpec(
        style_id="kinetic_karaoke",
        display_name="逐词高亮 · 卡点弹跳",
        summary="绑定词级时间戳，念到哪一词自动放大并高亮变色，高网感强节奏抓注意力。",
        animation="word_karaoke",
        effect="word_karaoke",
        font_family="Microsoft YaHei",
        font_size=50,
        font_weight=900,
        text_color="#E2E8F0",
        accent_color="#38BDF8",
        stroke_color="#020617",
        stroke_width=3,
        bg_color="transparent",
        border_radius=0,
        position="bottom",
        preview_bg="#0F172A",
        best_for=("短视频爆款", "快节奏种草", "Vibe Motion", "干货拆解"),
    ),
    SubtitleStyleSpec(
        style_id="glass_pill",
        display_name="毛玻璃胶囊 · 精致底栏",
        summary="半透明磨砂暗色圆角胶囊承托文字，在复杂花哨画面上依然 100% 清晰易读。",
        animation="pill_slide",
        effect="spring_pop",
        font_family="Microsoft YaHei",
        font_size=44,
        font_weight=700,
        text_color="#F8FAFC",
        accent_color="#38BDF8",
        stroke_color="transparent",
        stroke_width=0,
        bg_color="rgba(15, 23, 42, 0.78)",
        border_radius=999,
        position="bottom",
        preview_bg="#111827",
        best_for=("软件 UI 演示", "教程操作", "多图拼贴"),
    ),
    SubtitleStyleSpec(
        style_id="neon_cyber_glow",
        display_name="赛博霓虹 · 辉光脉冲",
        summary="冷青紫双色霓虹外发光 + 呼吸脉冲特效，完美契合硬核科技、3D 机甲与赛博视觉。",
        animation="neon_pulse",
        effect="neon_pulse",
        font_family="Microsoft YaHei",
        font_size=48,
        font_weight=800,
        text_color="#E0F2FE",
        accent_color="#22D3EE",
        stroke_color="#083344",
        stroke_width=2,
        bg_color="rgba(2, 6, 23, 0.56)",
        border_radius=12,
        position="bottom",
        preview_bg="linear-gradient(135deg, #020617, #1e1b4b)",
        best_for=("硬核科技", "赛博朋克", "3D 棚拍大片"),
    ),
    SubtitleStyleSpec(
        style_id="gold_luxury_serif",
        display_name="黑金奢华 · 电影烫金",
        summary="香槟金渐变高雅衬线体 + 电影柔焦渐现，适合高端发布会、汽车、腕表与品牌宣传片。",
        animation="fade_blur",
        effect="fade_blur",
        font_family="Noto Serif SC",
        font_size=46,
        font_weight=700,
        text_color="#FDE68A",
        accent_color="#F59E0B",
        stroke_color="#1C1917",
        stroke_width=2,
        bg_color="rgba(12, 10, 9, 0.65)",
        border_radius=6,
        position="bottom",
        preview_bg="linear-gradient(135deg, #0c0a09, #292524)",
        best_for=("高端品牌", "黑金发布会", "奢华质感"),
    ),
    SubtitleStyleSpec(
        style_id="typewriter_terminal",
        display_name="极客终端 · 机械打字机",
        summary="等宽代码字体 + 荧光绿终端光标逐字敲出，科技感与极客叙事辨识度极高。",
        animation="typewriter",
        effect="typewriter",
        font_family="Consolas",
        font_size=44,
        font_weight=700,
        text_color="#4ADE80",
        accent_color="#22C55E",
        stroke_color="#052E16",
        stroke_width=1,
        bg_color="rgba(2, 6, 23, 0.86)",
        border_radius=8,
        position="bottom",
        preview_bg="#020617",
        best_for=("开发者工具", "AI 科普", "数据解说"),
    ),
    SubtitleStyleSpec(
        style_id="pop_candy_bounce",
        display_name="元气糖果 · 果冻波浪",
        summary="高饱和糖果黄白撞色 + 粗圆描边 + 逐字果冻波浪弹跳，适合趣味、生活与儿童教育。",
        animation="wave_bounce",
        effect="wave_bounce",
        font_family="Microsoft YaHei",
        font_size=52,
        font_weight=900,
        text_color="#FEF08A",
        accent_color="#FB7185",
        stroke_color="#4C1D95",
        stroke_width=4,
        bg_color="transparent",
        border_radius=0,
        position="bottom",
        preview_bg="linear-gradient(135deg, #4c1d95, #db2777)",
        best_for=("元气种草", "儿童教育", "趣味手作"),
    ),
    SubtitleStyleSpec(
        style_id="comic_impact",
        display_name="二次元 · 漫画粗边冲击",
        summary="微斜粗黑硬边描边 + 亮粉/荧光青双色撞色 + 挤压拉伸入场，专为二次元与高能吐槽打造。",
        animation="comic_slam",
        effect="comic_slam",
        font_family="Microsoft YaHei",
        font_size=52,
        font_weight=900,
        text_color="#FFFFFF",
        accent_color="#FF2E63",
        stroke_color="#0B0B0F",
        stroke_width=4,
        bg_color="#0B0B0F",
        border_radius=4,
        position="bottom",
        preview_bg="#FFFBEB",
        best_for=("二次元风格", "漫画分格", "趣味安利", "情绪反转"),
    ),
    SubtitleStyleSpec(
        style_id="paper_minimal",
        display_name="白板极简 · 深炭灰",
        summary="专为浅白公式纸感与逻辑图解画布设计的深炭灰无衬线体 + 浅白柔晕，干净克制不抢镜。",
        animation="fade_clean",
        effect="fade_blur",
        font_family="Microsoft YaHei",
        font_size=44,
        font_weight=700,
        text_color="#0F172A",
        accent_color="#2563EB",
        stroke_color="#FFFFFF",
        stroke_width=1,
        bg_color="rgba(255, 255, 255, 0.90)",
        border_radius=10,
        position="bottom",
        preview_bg="#F8FAFC",
        best_for=("公式白板", "逻辑图解", "数学/架构推导"),
    ),
    SubtitleStyleSpec(
        style_id="cinema_serif",
        display_name="电影衬线 · 宽距极简",
        summary="高雅衬线体 + 舒展字距 + 柔和暗影，适合深度人文、纪实与高级品牌叙事。",
        animation="fade_clean",
        effect="fade_blur",
        font_family="Noto Serif SC",
        font_size=44,
        font_weight=600,
        text_color="#F1F5F9",
        accent_color="#F59E0B",
        stroke_color="#000000",
        stroke_width=1,
        bg_color="transparent",
        border_radius=0,
        position="bottom",
        preview_bg="#0B0F17",
        best_for=("品牌大片", "深度叙事", "纪录片感"),
    ),
)

_STYLE_MAP: Dict[str, SubtitleStyleSpec] = {s.style_id: s for s in SUBTITLE_STYLES}
DEFAULT_SUBTITLE_STYLE_ID = "modern_outline"


def list_subtitle_styles() -> List[Dict[str, object]]:
    """返回全部已注册动效字幕皮肤列表。"""
    return [s.to_dict() for s in SUBTITLE_STYLES]


def list_subtitle_effects() -> List[Dict[str, str]]:
    """返回全部可选字幕动态特效列表。"""
    return [dict(e) for e in SUBTITLE_EFFECTS]


def get_subtitle_style(style_id: str) -> SubtitleStyleSpec:
    """获取指定字幕皮肤，不存在时安全回退默认皮肤。"""
    key = (style_id or "").strip().lower()
    return _STYLE_MAP.get(key, _STYLE_MAP[DEFAULT_SUBTITLE_STYLE_ID])


def resolve_subtitle_style_for_paradigm(stage_container: str, requested_style: str = "auto") -> str:
    """当用户选择 auto 时，根据镜头视觉范式智能匹配最协调的字幕皮肤。"""
    req = (requested_style or "auto").strip().lower()
    if req and req != "auto":
        return req
    sc = (stage_container or "").strip().lower()
    if sc == "comic_panel":
        return "comic_impact"
    if sc in ("diagram_canvas", "collage_board"):
        return "paper_minimal"
    if sc in ("crisp_ui", "crisp_ui_showcase"):
        return "glass_pill"
    if sc == "studio_pbr_showcase":
        return "gold_luxury_serif"
    return "kinetic_karaoke"
