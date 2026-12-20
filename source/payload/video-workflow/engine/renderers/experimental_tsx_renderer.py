"""路线 1 核心引擎：Vibe-Motion 受控 AI 原创 3D/Shader 场景代码生成器。

双轨触发策略：
- 单镜触发：镜头 motion_spec 显式标记 `render_mode: "vibe_motion"` 或 `creative_custom_3d: true`；
- 全局触发：studio-settings.yaml 配置 `vibe_motion_mode: true` 或 `experimental_custom_tsx: true`（或环境变量）；
- 铁律保护：纯 2D 高清截图保护范式（crisp_ui / diagram_canvas / collage_board 等）始终走极速 2D 锐利轨。

安全闭环：@studio3d 高级画笔库 + 3D 灵感仓库基因混血 → 静态白名单安检 → 沙盒 tsc 编译自愈（最多 2 次）。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import json
import os
import re
import subprocess

from engine.contracts.paradigm_registry import is_sharpness_protected_paradigm
from engine.llm_adapter import OpenAICompatibleAdapter, load_llm_config
from engine.pipeline.process_supervisor import strip_ansi
from engine.renderers.vibe_skill_demos import VIBE_COMPILED_SKILL_DEMOS
from engine.skills.three_vault import build_three_vault_prompt_block
from engine.storage.atomic_io import atomic_write_json, atomic_write_text
from engine.storage.config_store import load_studio_settings
from engine.storage.run_store import resolve_effective_work_dir

ALLOWED_TSX_PACKAGES = {
    "react",
    "three",
    "remotion",
    "@remotion/three",
    "@react-three/fiber",
    "@react-three/drei",
    "@react-three/postprocessing",
    "postprocessing",
    "@craft3d",
    "@studio3d",
}

FORBIDDEN_R3F_HTML_TAGS = (
    "div", "span", "p", "img", "h1", "h2", "h3", "h4", "h5", "h6",
    "section", "header", "footer", "button", "ul", "ol", "li", "canvas", "svg",
)

STUDIO3D_API_GUIDE = """
【可直接从 "@studio3d" 导入的开源电影级 3D 高级画笔库（优先组合使用，严禁只拼低级 BoxGeometry）】
1. StudioEnvironment: HDRI 环境光罩与棚拍灯箱
   props: preset?: "studio_softbox" | "neon_cyber_rim" | "warm_golden_hour" | "obsidian_luxury" | "hdri_studio_small" | "hdri_dawn" | "hdri_night", intensity?: number, rotationY?: number
2. PbrMaterial: 5 套物理级 PBR 材质（放进 <mesh> 内部）
   props: preset?: "frosted_glass" | "liquid_crystal" | "brushed_titanium" | "iridescent_holo" | "obsidian_ceramic", color?: string, emissive?: string, emissiveIntensity?: number
3. CurlParticleField: 基于开源 cabbibo/glsl-curl-noise 的 GPU 流体涡流粒子物理场
   props: count?: number (1200~3500), mode?: "vortex" | "flow_ribbon" | "magnetic_assemble" | "beat_burst", primaryColor?: string, secondaryColor?: string, radius?: number, beatPulse?: number
4. CinemaCameraRig: 6 种电影运镜轨道
   props: preset?: "dolly_orbit" | "low_angle_hero" | "dolly_zoom" | "flythrough_spline" | "macro_focus" | "handheld_breath", distance?: number, target?: [number,number,number]
5. GLTFModelActor: 自动归一化高精 .glb 模型加载器（内置 "DamagedHelmet.glb"）
   props: src: string, targetSize?: number, position?: [number,number,number], rotation?: [number,number,number], materialOverride?: PbrMaterialPreset
""".strip()


def is_experimental_tsx_enabled(workflow_root: Path) -> bool:
    """检查是否开启了全局路线 1（Vibe-Motion 原创 TSX 通道）。"""
    env_flag = str(os.environ.get("VEW_EXPERIMENTAL_CUSTOM_TSX") or os.environ.get("VEW_VIBE_MOTION") or "").strip().lower()
    if env_flag in ("1", "true", "yes", "on"):
        return True
    if env_flag in ("0", "false", "no", "off"):
        return False
    settings = load_studio_settings(workflow_root)
    return bool(settings.get("vibe_motion_mode", False) or settings.get("experimental_custom_tsx", False))


def should_use_vibe_motion_for_shot(workflow_root: Path, motion_spec: Dict[str, Any]) -> bool:
    """双轨路由判断：2D 高清截图保护范式强制走极速 2D 轨；单镜标记或全局开启走路线 1。"""
    stage = str(motion_spec.get("stage_container") or motion_spec.get("template_id") or "").strip().lower()
    if is_sharpness_protected_paradigm(stage):
        return False
    props = motion_spec.get("props") if isinstance(motion_spec.get("props"), dict) else {}
    render_mode = str(motion_spec.get("render_mode") or props.get("render_mode") or "").strip().lower()
    if render_mode == "vibe_motion" or bool(motion_spec.get("creative_custom_3d") or props.get("creative_custom_3d")):
        return True
    return is_experimental_tsx_enabled(workflow_root)


def lint_custom_shot_tsx(code: str) -> List[str]:
    """静态安检：拦截未安装的第三方 import 与 R3F 3D 场景树内的非法 HTML DOM 标签。"""
    errors: List[str] = []
    if "export default" not in code:
        errors.append("缺少 `export default` 默认组件导出")

    for m in re.finditer(r"""import\s+[^'"]*?from\s+['"]([^'"]+)['"]""", code):
        pkg = m.group(1).strip()
        if pkg.startswith(".") or pkg in ("@craft3d", "@studio3d") or pkg.startswith(("@craft3d/", "@studio3d/")):
            continue
        root_pkg = "/".join(pkg.split("/")[:2]) if pkg.startswith("@") else pkg.split("/")[0]
        if root_pkg not in ALLOWED_TSX_PACKAGES:
            errors.append(
                f"禁止导入未安装的第三方包 `{pkg}`（仅允许白名单: {', '.join(sorted(ALLOWED_TSX_PACKAGES))}）"
            )

    found_html: List[str] = []
    for tag in FORBIDDEN_R3F_HTML_TAGS:
        if re.search(rf"<{tag}(?:\s|>|/)", code):
            found_html.append(f"<{tag}>")
    if found_html:
        errors.append(
            f"检测到非法 HTML 标签 {', '.join(found_html)}：customScene3D 渲染在 R3F <ThreeCanvas> 内部，严禁使用 HTML 标签"
        )
    return errors


def _extract_tsx_code(raw_text: str) -> str:
    text = raw_text.strip()
    fence = re.search(r"```(?:tsx|ts|typescript|jsx)?\s*\r?\n(.*?)\r?\n```", text, re.DOTALL | re.IGNORECASE)
    return fence.group(1).strip() if fence else text


def _typecheck_generated_tsx(scene_file: Path, studio_root: Path) -> Tuple[bool, str]:
    tsc_bin = studio_root / "node_modules" / ".bin" / ("tsc.cmd" if os.name == "nt" else "tsc")
    if not tsc_bin.is_file():
        return True, ""

    tmp_tsconfig = scene_file.parent / "tsconfig.check.json"
    studio_posix = str(studio_root).replace("\\", "/")
    scene_posix = str(scene_file.resolve()).replace("\\", "/")
    atomic_write_json(
        tmp_tsconfig,
        {
            "compilerOptions": {
                "target": "ES2022",
                "module": "ESNext",
                "moduleResolution": "bundler",
                "jsx": "react-jsx",
                "strict": False,
                "esModuleInterop": True,
                "skipLibCheck": True,
                "noEmit": True,
                "baseUrl": studio_posix,
                "paths": {
                    "@craft3d": [f"{studio_posix}/src/craft3d/index.ts"],
                    "@studio3d": [f"{studio_posix}/src/studio3d/index.ts"],
                },
                "typeRoots": [f"{studio_posix}/node_modules/@types"],
            },
            "files": [scene_posix],
        },
    )
    try:
        proc = subprocess.run(
            [str(tsc_bin), "-p", str(tmp_tsconfig), "--noEmit"],
            cwd=str(studio_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            check=False,
        )
        if proc.returncode == 0:
            return True, ""
        return False, (proc.stdout + "\n" + proc.stderr).strip()[-1500:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def try_generate_experimental_tsx(
    *,
    workspace_root: Path,
    workflow_root: Path,
    shot_id: str,
    motion_spec: Dict[str, Any],
    studio_root: Optional[Path],
    max_retries: int = 2,
    runtime_error_feedback: str = "",
    on_status: Optional[Callable[[str], None]] = None,
) -> Optional[Path]:
    """路线 1：按双轨策略调用 LLM 现场编写原创 3D/Shader ShotScene.tsx，经静态安检 + tsc 编译自愈。"""
    if not should_use_vibe_motion_for_shot(workflow_root, motion_spec):
        return None
    llm_cfg = load_llm_config(workspace_root=workspace_root, workflow_root=workflow_root)
    scene_mock = os.environ.get("VEW_SCENE_LLM_MOCK_FILE", "").strip()
    if not llm_cfg.api_key and not scene_mock:
        return None
    if studio_root is None or not studio_root.is_dir():
        return None

    fast_cfg = replace(llm_cfg, enable_thinking=False, timeout_seconds=min(llm_cfg.timeout_seconds, 55))
    adapter = OpenAICompatibleAdapter(config=fast_cfg, mock_file=Path(scene_mock) if scene_mock else None)
    scene_dir = resolve_effective_work_dir(workspace_root) / "generated-scenes" / shot_id
    scene_dir.mkdir(parents=True, exist_ok=True)
    scene_file = scene_dir / "ShotScene.tsx"
    if on_status:
        on_status(f"{shot_id} [Vibe-Motion 原创轨] 正在融合 3D 灵感基因编写定制场景代码...")

    vault_block = build_three_vault_prompt_block(workflow_root)
    allowed_list = ", ".join(sorted(ALLOWED_TSX_PACKAGES))
    user_prompt = (
        f"请为镜头 `{shot_id}` 现场编写独一无二的 `ShotScene.tsx`（纯 3D 视觉隐喻造景，不要套模板）：\n"
        f"```json\n{json.dumps(motion_spec, ensure_ascii=False, indent=2)}\n```\n\n"
        f"{STUDIO3D_API_GUIDE}\n\n"
        f"{VIBE_COMPILED_SKILL_DEMOS}\n\n"
        f"{vault_block}\n"
        "创作要求：围绕本镜的 visual_metaphor / headline 构造富有想象力的 3D 物理叙事场景，结合 StudioEnvironment、PbrMaterial、"
        "CurlParticleField、CinemaCameraRig 等高级原语与动画时间轴（使用 Remotion useCurrentFrame + spring/interpolate），"
        "严禁输出简陋纯色方块，严禁在 3D 树中使用 HTML 标签。"
    )
    if runtime_error_feedback:
        user_prompt += "\n\n【上一次渲染报错，请针对性修复】\n" + strip_ansi(runtime_error_feedback)[-1000:]

    messages = [
        {
            "role": "system",
            "content": (
                "你是顶级 Three.js + Remotion 电影级 3D 动效导演。请只输出一段完整可编译的 TSX 代码块。"
                "必须默认导出 `export default function ShotScene(props: any)`（运行在 R3F <ThreeCanvas> 内部，返回 Three.js JSX 元素如 <>...</>），"
                f"严禁使用任何 HTML 标签，仅允许导入白名单: `{allowed_list}`。"
            ),
        },
        {"role": "user", "content": user_prompt},
    ]

    def _validator(raw_text: str) -> Tuple[Optional[Path], List[str]]:
        code = _extract_tsx_code(raw_text)
        errs = lint_custom_shot_tsx(code)
        if errs:
            return None, errs
        atomic_write_text(scene_file, code + "\n")
        ok, err_txt = _typecheck_generated_tsx(scene_file, studio_root)
        return (scene_file, []) if ok else (None, [f"tsc 编译失败:\n{strip_ansi(err_txt)}"])

    try:
        return adapter.chat_with_validation(messages=messages, validator=_validator, max_retries=max_retries).parsed
    except Exception:  # noqa: BLE001
        scene_file.unlink(missing_ok=True)
        return None
