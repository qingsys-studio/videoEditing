"""单镜导演精调服务（Shot Refiner）：支持一句自然语言精修单镜电影语法并重新编译程序指令。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import json
import re

from engine.cinema.direction_compiler import compile_shot_cinema_grammar
from engine.llm_adapter import OpenAICompatibleAdapter, load_llm_config


def _apply_heuristic_refine(grammar: Dict[str, Any], instruction: str) -> List[str]:
    """确定性关键词精修：无 LLM 或离线时依然可以秒级精准调整电影语法。"""
    txt = instruction.lower()
    changes: List[str] = []

    if any(k in txt for k in ("极特写", "ecu")):
        grammar["shot_size"] = "ECU"
        changes.append("景别→ECU 极特写")
    elif any(k in txt for k in ("特写", "cu")):
        grammar["shot_size"] = "CU"
        changes.append("景别→CU 特写")
    elif any(k in txt for k in ("全景", "远景", "ws")):
        grammar["shot_size"] = "WS"
        changes.append("景别→WS 全景")
    elif any(k in txt for k in ("俯拍", "桌面", "画布")):
        grammar["shot_size"] = "TOP_DOWN"
        changes.append("景别→TOP_DOWN 俯拍桌面")

    if any(k in txt for k in ("甩镜", "急推", "whip")):
        grammar["camera_move"] = "whip_pan"
        changes.append("运镜→whip_pan 高速甩镜")
    elif any(k in txt for k in ("希区柯克", "变焦", "dolly_zoom")):
        grammar["camera_move"] = "dolly_zoom"
        changes.append("运镜→dolly_zoom 希区柯克变焦")
    elif any(k in txt for k in ("俯冲", "滑行", "画布")):
        grammar["camera_move"] = "canvas_swoop"
        changes.append("运镜→canvas_swoop 无限画布俯冲")
    elif any(k in txt for k in ("环绕", "orbit")):
        grammar["camera_move"] = "orbit_reveal"
        changes.append("运镜→orbit_reveal 弧形环绕")
    elif any(k in txt for k in ("手持", "呼吸")):
        grammar["camera_move"] = "handheld_push"
        changes.append("运镜→handheld_push 手持推进")

    if any(k in txt for k in ("强运动模糊", "加运动模糊", "运动模糊")):
        grammar["motion_blur_strength"] = 14.0
        changes.append("运动模糊→14px")
    elif any(k in txt for k in ("去模糊", "不要模糊", "清晰")):
        grammar["motion_blur_strength"] = 0.0
        changes.append("运动模糊→0px")

    if any(k in txt for k in ("虚到实", "拉焦", "对焦")):
        grammar["rack_focus"] = "blur_to_sharp"
        changes.append("拉焦→blur_to_sharp 虚到实")
    elif any(k in txt for k in ("实到虚", "虚化退出")):
        grammar["rack_focus"] = "sharp_to_blur"
        changes.append("拉焦→sharp_to_blur 实到虚")

    if any(k in txt for k in ("提前", "j-cut", "jcut", "先声")):
        grammar["cut_logic"] = "j_cut"
        changes.append("剪辑→J-Cut 声音先行入画")
    elif any(k in txt for k in ("匹配切", "match")):
        grammar["cut_logic"] = "match_cut"
        changes.append("剪辑→Match Cut 匹配切")

    if any(k in txt for k in ("前景遮挡", "前景", "遮挡")):
        grammar["foreground_prop"] = "desk_silhouette"
        changes.append("前景→desk_silhouette 纵深遮挡")
    elif any(k in txt for k in ("光斑", "bokeh")):
        grammar["foreground_prop"] = "bokeh_edge"
        changes.append("前景→bokeh_edge 浅景深光斑")
    elif any(k in txt for k in ("光条", "炫光")):
        grammar["foreground_prop"] = "lens_flare_bar"
        changes.append("前景→lens_flare_bar 变形镜头光条")

    return changes


def refine_shot_with_instruction(
    *,
    workspace_root: Path,
    workflow_root: Path,
    shot: Dict[str, Any],
    shot_index: int,
    instruction: str,
) -> Tuple[Dict[str, Any], List[str]]:
    """根据用户自然语言精调单镜 cinema_grammar，并重新编译出程序执行指令与中文解释。"""
    grammar = dict(shot.get("cinema_grammar") or {})
    notes: List[str] = []

    llm_cfg = load_llm_config(workspace_root=workspace_root, workflow_root=workflow_root)
    if llm_cfg.api_key:
        try:
            adapter = OpenAICompatibleAdapter(config=llm_cfg)
            resp = adapter.chat_completions(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是电影导演助理。根据用户精调意见修改单个镜头的 cinema_grammar JSON。"
                            "只输出合法 JSON 对象，字段限定：shot_size(ECU/CU/MCU/MS/WS/EWS/TOP_DOWN), "
                            "camera_move(dolly_in/whip_pan/orbit_reveal/dolly_zoom/canvas_swoop/tracking_slide/handheld_push/static_lock), "
                            "cut_logic(match_cut/j_cut/l_cut/whip_cut/action_cut/contrast_cut/dissolve_breath), "
                            "rack_focus(none/blur_to_sharp/sharp_to_blur/pull_mid), "
                            "foreground_prop(none/bokeh_edge/desk_silhouette/lens_flare_bar/code_glass), "
                            "motion_blur_strength(0..20), director_intent(中文简述)。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"当前镜头语法：\n{json.dumps(grammar, ensure_ascii=False)}\n用户精调要求：{instruction}",
                    },
                ],
                temperature=0.2,
                max_tokens=400,
            )
            raw = resp.content.strip()
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, dict):
                    grammar.update(parsed)
                    notes.append("已由 AI 导演精修电影语法")
        except Exception:  # noqa: BLE001
            pass

    if not notes:
        notes = _apply_heuristic_refine(grammar, instruction) or ["已按导演指令刷新光学与运镜参数"]

    if instruction.strip():
        grammar["director_intent"] = instruction.strip()

    shot["cinema_grammar"] = grammar
    compiled = compile_shot_cinema_grammar(shot, index=shot_index)
    shot["cinema_grammar"] = compiled["normalized_grammar"]
    shot["compiled_directives"] = {
        "optical_shell": compiled["optical_shell"],
        "camera_preset": compiled["camera_preset"],
        "audio_lead_sec": compiled["audio_lead_sec"],
        "translation_explain": compiled["translation_explain"],
    }
    if shot_index > 0:
        shot["transition_in"] = compiled["transition_in"]
        shot["transition_duration_sec"] = compiled["transition_duration_sec"]
    ms = shot.get("motion_spec")
    if isinstance(ms, dict):
        props = ms.setdefault("props", {})
        if isinstance(props, dict):
            props["optical_shell"] = compiled["optical_shell"]
            props["camera_preset"] = compiled["camera_preset"]

    return shot, notes
