"""电影工业导演流程契约（Director Treatment + Cinema Shot Grammar + Compiled Directives）。

纯契约层，零外部 IO 与上层依赖，定义“专业拍片设计 -> 程序化执行参数”的标准数据结构。
"""

from __future__ import annotations

from typing import Dict, Tuple

SHOT_SIZES: Tuple[str, ...] = ("ECU", "CU", "MCU", "MS", "WS", "EWS", "TOP_DOWN")

SHOT_SIZE_LABELS: Dict[str, str] = {
    "ECU": "极特写（压迫/细节冲击）",
    "CU": "特写（主体情绪聚焦）",
    "MCU": "中近景（信息主体）",
    "MS": "中景（空间与主体平衡）",
    "WS": "全景（建立空间世界观）",
    "EWS": "大远景（宏大史诗纵深）",
    "TOP_DOWN": "俯拍桌面（无限画布俯冲）",
}

CAMERA_MOVES: Tuple[str, ...] = (
    "dolly_in",
    "whip_pan",
    "orbit_reveal",
    "dolly_zoom",
    "canvas_swoop",
    "tracking_slide",
    "handheld_push",
    "static_lock",
)

CAMERA_MOVE_LABELS: Dict[str, str] = {
    "dolly_in": "推轨逼近（聚焦重点）",
    "whip_pan": "高速甩镜（强节奏衔接）",
    "orbit_reveal": "弧形环绕（三维立体亮相）",
    "dolly_zoom": "希区柯克变焦（心理张力拉伸）",
    "canvas_swoop": "无限画布高速俯冲滑行",
    "tracking_slide": "横向跟拍滑移（带前景视差）",
    "handheld_push": "手持呼吸推进（纪实临场感）",
    "static_lock": "三脚架定格（信息清晰停顿）",
}

CUT_LOGICS: Tuple[str, ...] = (
    "match_cut",
    "j_cut",
    "l_cut",
    "whip_cut",
    "action_cut",
    "contrast_cut",
    "dissolve_breath",
)

CUT_LOGIC_LABELS: Dict[str, str] = {
    "match_cut": "几何/动势匹配切（Match Cut）",
    "j_cut": "声音先行入画（J-Cut）",
    "l_cut": "声音延续过渡（L-Cut）",
    "whip_cut": "甩镜动势连切（Whip Cut）",
    "action_cut": "动作顺接剪辑（Action Cut）",
    "contrast_cut": "冷暖/静动情绪反差切",
    "dissolve_breath": "呼吸叠化过渡",
}

RACK_FOCUS_MODES: Tuple[str, ...] = ("none", "blur_to_sharp", "sharp_to_blur", "pull_mid")

FOREGROUND_PROPS: Tuple[str, ...] = ("none", "bokeh_edge", "desk_silhouette", "lens_flare_bar", "code_glass")

CINEMA_STYLE_ID = "cinema-director-vibe"
