"""动态美学宪章契约（Aesthetic Charter）：固化去 PPT 化、60-30-10 配色与底色融合铁律。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List
import yaml


@dataclass(frozen=True)
class AestheticCharter:
    """ClipForge Studio 内置高级动态视觉美学宪章。"""

    id: str = "vibe_editorial_cinema_v1"
    name: str = "高级动态视觉美学宪章"
    forbid_ppt_header: bool = True
    forbid_corner_pills: bool = True
    max_headline_chars: int = 10
    min_whitespace_ratio: float = 0.35
    color_ratio_rule: str = "60-30-10（60%纯净呼吸空间 + 30%主体材质色 + 10%单一克制点缀色）"
    surface_harmony_rule: str = (
        "浅白底软件/网页截图严禁整张生硬贴在黑金宇宙背景上；必须使用 ROI 局部特写裁切，"
        "或自动切换至暖米白手稿无缝画布（editorial_paper_canvas）实现明暗和谐。"
    )
    anti_patterns: List[str] = field(
        default_factory=lambda: [
            "左上角挂死板栏目标题栏（如 | 左改右变）",
            "右上角挂网页风圆角状态胶囊（如 2.5D DEPTH POP-OUT）",
            "画框套画框（粗发光蓝框套黑框再套大白底网页）",
            "与主题无关的通用 3D 几何石头凑镜头",
            "青紫粉高饱和廉价霓虹同时混闪",
        ]
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "forbid_ppt_header": self.forbid_ppt_header,
            "forbid_corner_pills": self.forbid_corner_pills,
            "max_headline_chars": self.max_headline_chars,
            "min_whitespace_ratio": self.min_whitespace_ratio,
            "color_ratio_rule": self.color_ratio_rule,
            "surface_harmony_rule": self.surface_harmony_rule,
            "anti_patterns": list(self.anti_patterns),
        }


DEFAULT_AESTHETIC_CHARTER = AestheticCharter()


def load_aesthetic_charter(workflow_root: Path) -> AestheticCharter:
    """从 skills/art-direction/aesthetic-charter.yaml 加载美学宪章（缺失时回退内置默认）。"""
    path = Path(workflow_root) / "skills" / "art-direction" / "aesthetic-charter.yaml"
    if not path.is_file():
        return DEFAULT_AESTHETIC_CHARTER
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return DEFAULT_AESTHETIC_CHARTER
        return AestheticCharter(
            id=str(raw.get("id") or DEFAULT_AESTHETIC_CHARTER.id),
            name=str(raw.get("name") or DEFAULT_AESTHETIC_CHARTER.name),
            forbid_ppt_header=bool(raw.get("forbid_ppt_header", True)),
            forbid_corner_pills=bool(raw.get("forbid_corner_pills", True)),
            max_headline_chars=int(raw.get("max_headline_chars") or 10),
            min_whitespace_ratio=float(raw.get("min_whitespace_ratio") or 0.35),
            color_ratio_rule=str(raw.get("color_ratio_rule") or DEFAULT_AESTHETIC_CHARTER.color_ratio_rule),
            surface_harmony_rule=str(raw.get("surface_harmony_rule") or DEFAULT_AESTHETIC_CHARTER.surface_harmony_rule),
            anti_patterns=[str(x) for x in (raw.get("anti_patterns") or DEFAULT_AESTHETIC_CHARTER.anti_patterns)],
        )
    except Exception:  # noqa: BLE001
        return DEFAULT_AESTHETIC_CHARTER


def build_aesthetic_prompt_block(workflow_root: Path) -> str:
    """生成注入给 Stage 2 导演规划器的高审美硬约束提示块。"""
    ch = load_aesthetic_charter(workflow_root)
    anti_lines = "\n".join(f"  - 禁止：{item}" for item in ch.anti_patterns)
    return (
        f"### {ch.name}（{ch.id} · 强制执行）\n"
        f"- **配色铁律**：{ch.color_ratio_rule}\n"
        f"- **底色融合铁律**：{ch.surface_harmony_rule}\n"
        f"- **去 PPT 化与静态图演活舞台选用指南**：\n"
        f"  1. 若素材 `layout_pattern == left_2d_right_3d`（左 2D 平面 + 右 3D 成品），优先使用 `stage_container: roi_reveal_2d`，"
        f"由引擎自动按多模态 ROI 焦点框把静态图演活成「左 2D 实时编辑 -> 光束飞线 -> 右 3D 破框成型」的动态因果过程！\n"
        f"  2. 若素材 `surface_tone == light_white`（白底后台/文档图），优先使用 `stage_container: editorial_paper_canvas`（暖米白数学手稿无缝画布 + 物理投影悬浮卡片）或 `roi_reveal_2d` 局部裁切特写，严禁把整张大白底网页直接硬贴在黑金宇宙背景中央。\n"
        f"  3. 严禁安排无意义的通用 3D 几何石头（如单独转一颗二十面体）；3D 舞台必须绑定真实产品视觉或服务于叙事隐喻。\n"
        f"  4. 标题字数克制（≤ {ch.max_headline_chars} 字），画面不堆砌 PPT 页眉栏与装饰胶囊。\n"
        f"- **绝对反模式清单**：\n{anti_lines}"
    )
