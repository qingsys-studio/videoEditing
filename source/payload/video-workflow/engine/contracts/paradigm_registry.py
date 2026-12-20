"""可插拔视觉表达范式注册表（零业务依赖，单点扩展 2D/3D 视觉范式）。

设计原则：
- 每新增一种视觉范式，仅需在此注册元数据并在 MotionStudio/src/paradigms/registry.tsx 注册对应组件；
- 明确区分 2D 像素级锐利管线（protect_sharpness=True，彻底禁用 Bloom/色差）与 3D 空间管线；
- 支持单条视频按镜头自由混搭不同范式。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class VisualParadigmSpec:
    """单个视觉表达范式的标准声明。"""

    paradigm_id: str
    display_name: str
    render_pipeline: str  # "2d_crisp" | "3d_spatial"
    protect_sharpness: bool
    summary: str
    best_for: Tuple[str, ...]
    props_hint: str

    def to_dict(self) -> Dict[str, object]:
        data = asdict(self)
        data["best_for"] = list(self.best_for)
        return data


VISUAL_PARADIGMS: Tuple[VisualParadigmSpec, ...] = (
    VisualParadigmSpec(
        paradigm_id="diagram_canvas",
        display_name="逻辑图解 · 无限白板画布",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="2D 矢量无限画布：节点框 + 有向贝塞尔连线生长 + 数据光点 + 分步镜头推拉聚焦（支持内嵌高清原图）。",
        best_for=("痛点拆解", "架构/原理图解", "数学/逻辑推演", "工作流步骤演示", "知识科普"),
        props_hint="board_theme('paper_formula'|'blueprint_dark'|'minimal_grid'), nodes[{id,badge,label,detail,x,y,highlight,image_url}], edges[{from,to,label}]",
    ),
    VisualParadigmSpec(
        paradigm_id="collage_board",
        display_name="公式白板 · 高清卡片拼贴",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="浅白纸感 + 淡淡数学公式/代码纹理底图，悬浮多张像素级锐利高清卡片，2D 镜头飞掠聚焦。",
        best_for=("开场高密度展示", "多素材总览", "案例拼贴", "对比评测", "自媒体 Vibe Motion 风格"),
        props_hint="headline, subtext, screenshot_assets[] (支持 2~6 张高清图)",
    ),
    VisualParadigmSpec(
        paradigm_id="crisp_ui",
        display_name="高清保真 UI 展示",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="严格守护原图清晰度：纯 2D 像素对齐展示产品截图，零 Bloom/零色差，搭配局部高亮聚焦框。",
        best_for=("软件界面精讲", "功能细节演示", "数据面板特写", "教程操作展示"),
        props_hint="headline, subtext, screenshot_asset, focus_x(0..1), focus_y(0..1), board_theme('dark'|'light')",
    ),
    VisualParadigmSpec(
        paradigm_id="comic_panel",
        display_name="二次元 · 2D 漫画分格",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="纯 2D 漫画斜切分格 + 粗黑硬边描边 + 网点纸 + 放射集中速度线 + 冲击帧 + 拟声词爆点（支持暖黄与暗夜霓虹双配色）。",
        best_for=("二次元风格", "情绪反转爆点", "高能吐槽/安利", "轻快娱乐科普"),
        props_hint="headline, comic_sfx(如'BANG!'/'刷!'), screenshot_assets[] (1~2张), accent_color, color_theme('neon_cyber'可切暗夜霓虹漫画)",
    ),
    VisualParadigmSpec(
        paradigm_id="kinetic_type",
        display_name="潮酷杂志 · 动力学大字",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="墨黑/焦糖橙/荧光酸绿波普杂志风 + 流动英文跑马灯 + 巨型镂空滑动字 + 胶片齿孔高清取景框。",
        best_for=("潮流开场破冰", "自媒体态度宣言", "高节奏混剪", "创意种草"),
        props_hint="headline, subline, tags[], screenshot_asset",
    ),
    VisualParadigmSpec(
        paradigm_id="data_story",
        display_name="动态数据 · 3D 等轴积木",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="深紫电光等高线背景 + 实时滚数大指标 + 弹簧生长柱状图 + 3D 等轴测积木堆叠 + 手绘虚线引导箭头。",
        best_for=("数据拆解", "效率/增长对比", "硬核科普", "商业复盘"),
        props_hint="headline, metric_value, metric_suffix, metric_label, screenshot_asset",
    ),
    VisualParadigmSpec(
        paradigm_id="voxel_stage",
        display_name="潮玩世界 · 3D 等轴积木舞台",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="深松石×焦糖珊瑚撞色舞台 + 弹跳彩色 3D 等轴测积木矩阵 + 虚线轨道 + 错落高清双卡片与手绘波浪线。",
        best_for=("创意混搭演示", "趣味科普", "潮玩/设计感短片", "Vibe Motion 风格"),
        props_hint="headline, screenshot_assets[] (1~2张)",
    ),
    VisualParadigmSpec(
        paradigm_id="laser_prism",
        display_name="全息镭射 · 炫酷光影大片",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="底层真 GLSL 全息薄膜干涉与液态激光着色器（踩 BGM 真实鼓点脉冲）+ 4 种动态构图变体 + 音频频谱 + 100% 锐利高清画面。",
        best_for=("炫酷科技/潮牌大片", "音乐卡点高潮", "赛博/镭射视觉冲击", "发布会高能开场"),
        props_hint="headline, subline, screenshot_asset, layout_variant('split_left'|'split_right'|'center_hero'|'diagonal_float')",
    ),
    VisualParadigmSpec(
        paradigm_id="zen_ink",
        display_name="青山绿水 · 东方水墨意境",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="底层真 GLSL 千里江山四层青绿山水视差 + 流动水墨云雾 + 宣纸肌理 + 竖排书法衬线与朱砂印章 + 极简留白画框。",
        best_for=("国风/人文/旅拍", "禅意/品牌故事", "青山绿水意境金句", "快慢节奏反差留白"),
        props_hint="headline, subline, seal_text(2字印章), screenshot_asset, layout_variant('split_left'|'split_right')",
    ),
    VisualParadigmSpec(
        paradigm_id="ui_popout_25d",
        display_name="2.5D 破屏弹出 · 拟真交互巡航",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="2.5D 透视产品屏幕 + 玻璃镜面扫光 + 拟真鼠标飞入点击波纹 + 核心功能区沿 Z 轴破屏浮出 1.5x 清晰特写卡片。",
        best_for=("让静态产品截图活起来", "核心功能深度讲解", "SaaS/App 交互演示", "Apple 风格产品特写"),
        props_hint="headline, subline, callout_title, callout_detail, focus_x(0.2..0.8), focus_y(0.2..0.7), screenshot_asset",
    ),
    VisualParadigmSpec(
        paradigm_id="cinema_corridor_3d",
        display_name="真 3D 镜面走廊 · 悬浮电影巨幕",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="真 Three.js 3D 空间走廊 + 发光拱门 + 镜面地面倒影 + 金属厚边框多屏巨幕 + 16x 清晰无泛光纹理 + 电影摄影机高速俯冲穿梭。",
        best_for=("震撼 3D 电影级开场", "多界面宏大展示", "科技发布会大片", "极强空间纵深感"),
        props_hint="headline, subline, screenshot_assets[] (1~3张)",
    ),
    VisualParadigmSpec(
        paradigm_id="voxel_world_3d",
        display_name="真 3D 光照积木物理世界",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="真 Three.js PBR 物理光照彩色立体积木阵列（重力弹落 + 实时旋转高光阴影）环绕中央悬浮 3D 产品巨幕，摄影机弧线环绕。",
        best_for=("潮玩/创意视觉大片", "Vibe Motion 3D 积木世界", "高饱和节奏高潮", "2D/3D 混搭亮点"),
        props_hint="headline, subline, screenshot_asset",
    ),
    VisualParadigmSpec(
        paradigm_id="blackhole_cinema",
        display_name="星际黑洞 · 引力透镜奇观",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="真 GLSL 光线步进（Ray Marching）时空弯曲引力透镜黑洞 + 旋转炽热吸积盘 + 爱因斯坦光子环 + ACES 电影级调色（无相框史诗镜头）。",
        best_for=("震撼科幻/宇宙开场", "纯大字情绪爆点镜", "硬核科技大片", "高概念视觉转折"),
        props_hint="headline, subline",
    ),
    VisualParadigmSpec(
        paradigm_id="rain_glass_bokeh",
        display_name="雨夜玻璃 · 水滴折射与暖光散景",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="Shadertoy《Heartfelt》级多层雨滴滑落 + 凸透镜真实法线折射 + 城市夜景暖金/青蓝圆形散景（Bokeh）电影镜头。",
        best_for=("情感/故事感/电影旁白", "都市夜景氛围", "慢节奏呼吸留白", "高级品牌短片"),
        props_hint="headline, subline, show_media(bool), screenshot_asset",
    ),
    VisualParadigmSpec(
        paradigm_id="snow_godrays_3d",
        display_name="3D 景深暴雪 · 体积丁达尔光束",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="真 Three.js 4500 颗 GPU 景深散景雪花粒子 + 3 道体积丁达尔斜射光束（God Rays）+ 冷暖电影雾境（无相框沉浸史诗大字）。",
        best_for=("冬日/浪漫/史诗氛围", "情绪升华高潮", "无边框电影金句", "影视级3D粒子造景"),
        props_hint="headline, subline",
    ),
    VisualParadigmSpec(
        paradigm_id="aurora_flare_cinema",
        display_name="北极极光 · 电影变形炫光与融图",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="真 GLSL 三层立体北极极光帷幕 + 冰湖倒影 + 变形宽银幕水平炫光（Anamorphic Lens Flare）+ 可选无硬边框柔光沉浸融图。",
        best_for=("极光/未来感视觉", "无相框沉浸画面展示", "高光收尾大片", "电影炫光卡点"),
        props_hint="headline, subline, blend_media(bool), screenshot_asset",
    ),
    VisualParadigmSpec(
        paradigm_id="studio_pbr_showcase",
        display_name="商业棚拍 PBR · 玻璃金属与 GLTF 3D",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="HDRI 环境光罩 + 物理折射玻璃/全息金属 PBR 材质 + Curl Noise GPU 涡流粒子 + 电影运镜轨道，支持直接加载高精 .glb 模型。",
        best_for=("高端产品质感大片", "3D 模型展示", "科技/奢华视觉隐喻", "物理光影开场"),
        props_hint="headline, subline, kicker, env_preset, material_preset, camera_preset, curl_mode, glb_model, accent_color",
    ),
    VisualParadigmSpec(
        paradigm_id="infinite_canvas",
        display_name="连续无限画布 · 摄影机俯冲",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="把 3~6 张素材、公式/手绘批注错落铺在同一张超大 2.5D 桌面上，摄影机带方向性运动模糊与景深连续俯冲滑行，彻底消灭 PPT 翻页感。",
        best_for=("多素材连续叙事", "Vibe-Motion 长卷", "概念推演", "去 PPT 化大片"),
        props_hint="headline, subline, canvas_theme(paper_formula|blueprint_dark|film_desk), screenshot_assets[], callouts[], camera_path",
    ),
    VisualParadigmSpec(
        paradigm_id="split_scan_ar",
        display_name="双层遮罩扫描 · 现实与代码透视",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="发光扫描线横扫真实画面/录屏，一侧保持高清原画，另一侧实时剥离出半透明 3D 线框、深度坐标(z=1.98m)与底部滚动代码覆层。",
        best_for=("AI/技术原理拆解", "硬核 Vibe-Motion", "前后对比冲击", "动态画面魔法层"),
        props_hint="headline, subline, screenshot_asset, code_lines[], scan_direction(left_to_right|right_to_left), depth_tags[]",
    ),
    VisualParadigmSpec(
        paradigm_id="roi_reveal_2d",
        display_name="ROI 静态演活 · 左2D编辑转右3D成型",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="消费多模态识别出的局部焦点坐标（roi_left / roi_right），自动切除浏览器白边，把静态对比截图演活为「左 2D 实时操作 -> 光束飞线 -> 右 3D 破框弹出」的三拍因果大片。",
        best_for=("左2D右3D软件截图", "前后对比静态图演活", "消除白底网页割裂感", "核心功能特写"),
        props_hint="headline, screenshot_asset, roi_left[x,y,w,h], roi_right[x,y,w,h]",
    ),
    VisualParadigmSpec(
        paradigm_id="editorial_paper_canvas",
        display_name="暖米白手稿 · 无框卡片无限画布",
        render_pipeline="2d_crisp",
        protect_sharpness=True,
        summary="暖米纸肌理 + 柔和数学/代码手稿底纹 + 去边框纯自然投影悬浮多卡片流 + 物理光学动态模糊，彻底解决白底截图与暗黑背景割裂的高级杂志风画布。",
        best_for=("白底软件/网页多图串联", "知识科普与设计推演", "去 PPT 化高级视觉", "Vibe-Motion 叙事长卷"),
        props_hint="headline, screenshot_assets[], callouts[], paper_tone(warm_cream)",
    ),
    VisualParadigmSpec(
        paradigm_id="voxel_scene_builder_3d",
        display_name="3D 体素积木 · 场景生长搭建引擎",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="对标 Vibe-Motion 积木橘猫搭建奇观：青色全息线框蓝图预显 -> 数百块体素积木从空中带弹簧惯性飞入咔哒落位 -> 温润哑光 PBR 材质实体化（支持 voxel_cat_desk / expo_booth_assembly / city_block_rise 三套高精蓝图，绝不过曝）。",
        best_for=("零素材纯程序生成奇观", "3D 品牌展台拔地搭建", "积木萌宠/城市/机房建造过程", "震撼电影级开场与高潮"),
        props_hint="blueprint_preset(voxel_cat_desk|expo_booth_assembly|city_block_rise), screenshot_asset, accent_color",
    ),
    VisualParadigmSpec(
        paradigm_id="great_circle_globe_3d",
        display_name="极简黑金 · 3D 地球大圆航线",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="60-30-10 克制美学标杆：纯黑宇宙 + 暗深海蓝 3D 地球曲率网格 + 单一琥珀金发光大圆弧线 + 极简衬线大数字与宽字距地标排版（零 PPT 框、零廉价霓虹）。",
        best_for=("零素材宏观叙事", "全球连接/跨洲尺度对比", "高级品牌/科普视觉呼吸镜"),
        props_hint="kicker, metric, unit, origin, destination, region_en, region_zh, accent_color",
    ),
    VisualParadigmSpec(
        paradigm_id="terrain_radar",
        display_name="3D 线框地形雷达",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="Three.js 3D 线框地形网格 + 发光等高线与雷达扫描波（纯空间隐喻，不用于承载小字 UI 截图）。",
        best_for=("航空/GIS/空间测绘隐喻", "宏观开场氛围"),
        props_hint="headline, subtext, accent_color",
    ),
    VisualParadigmSpec(
        paradigm_id="trajectory_arc",
        display_name="3D 空间航迹飞线",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="Three.js 3D 贝塞尔发光飞线与高速流动粒子束（纯空间连接隐喻）。",
        best_for=("全球网络/航线/信号传输隐喻", "速度感过场"),
        props_hint="headline, subtext, accent_color",
    ),
    VisualParadigmSpec(
        paradigm_id="particle_metaphor",
        display_name="3D 粒子流体隐喻",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="Three.js 三维粒子汇聚/流场动画（仅用于抽象视觉隐喻或情绪转场）。",
        best_for=("抽象概念引入", "氛围转场"),
        props_hint="headline, subtext, accent_color",
    ),
    VisualParadigmSpec(
        paradigm_id="kinetic_headline",
        display_name="动力学大字金句",
        render_pipeline="3d_spatial",
        protect_sharpness=False,
        summary="高冲击力大字排版与指标跳动，适合强记忆点收尾或章节分隔。",
        best_for=("金句强调", "核心数据冲击", "片尾 CTA 收尾"),
        props_hint="headline, subtext, metric_value, metric_suffix, metric_label",
    ),
)

_PARADIGM_MAP: Dict[str, VisualParadigmSpec] = {p.paradigm_id: p for p in VISUAL_PARADIGMS}
VALID_PARADIGM_IDS = frozenset(_PARADIGM_MAP.keys()) | frozenset(
    {"crisp_ui_showcase", "particle_vortex", "spatial_screen", "glass_browser_3d", "device_mockup_float", "macro_magnifier", "multi_screen_cascade"}
)


def list_visual_paradigms() -> List[Dict[str, object]]:
    """返回全部已注册视觉范式的序列化字典列表。"""
    return [p.to_dict() for p in VISUAL_PARADIGMS]


def get_visual_paradigm(paradigm_id: str) -> Optional[VisualParadigmSpec]:
    key = (paradigm_id or "").strip().lower()
    if key == "crisp_ui_showcase":
        key = "crisp_ui"
    return _PARADIGM_MAP.get(key)


def is_sharpness_protected_paradigm(stage_container: str) -> bool:
    spec = get_visual_paradigm(stage_container)
    return bool(spec and spec.protect_sharpness)


def build_paradigm_prompt_block() -> str:
    """生成供 AI 导演与 Stage 2 分镜规划器消费的可插拔视觉范式指南。"""
    lines = [
        "【核心清晰度铁律】凡是需要展示用户真实产品截图、软件 UI 或文字卡片的镜头，必须优先选用 `2d_crisp` 像素级锐利范式（`crisp_ui` / `collage_board` / `diagram_canvas` / `comic_panel`），严禁把带清晰小字的截图塞进 3D 泛光容器导致发糊！",
        "【单片自由混搭原则】一条视频内鼓励按每幕功能混搭不同范式（例如：开场 `collage_board` 或 `diagram_canvas` 抛痛点 -> 中段 `crisp_ui` 清晰展示真实界面 -> 高能反转用 `comic_panel` -> 结尾 `kinetic_headline` 或 `diagram_canvas` 收尾）。",
        "",
        "可用视觉范式清单（填入 `motion_spec.stage_container`）：",
    ]
    for p in VISUAL_PARADIGMS:
        pipe_tag = "2D锐利保真" if p.render_pipeline == "2d_crisp" else "3D空间隐喻"
        lines.append(
            f"- `{p.paradigm_id}` ({p.display_name} · {pipe_tag}): {p.summary} 适用：{', '.join(p.best_for)}。参数提示：{p.props_hint}"
        )
    return "\n".join(lines)
