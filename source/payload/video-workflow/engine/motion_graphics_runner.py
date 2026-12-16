"""Stage 4.5 程序化动画增量渲染调度器与音效事件汇总器。

职责：
1. 扫描 edit-blueprint.yaml 中全部 shot_kind == "motion_graphic" 的镜头。
2. 计算确定性 SHA256 缓存键（motion_spec + 关联截图文件内容 + 分辨率/FPS/时长 + 渲染器标识），
   命中缓存且 production/rendered-graphics/<shot_id>.mp4 存在时直接复用。
3. 优先调用已配置的外部 MotionStudio CLI（VEW_MOTION_STUDIO_CLI 或 runtime/motion-studio.yaml），
   未配置时安全降级为携带 visual_metaphor / camera_rig / headline 元数据的高对比确定性占位片段，
   并用 ffprobe 验证成片流。
4. 自动提取 motion_spec.sfx_cues 与外部 CLI 产出的 shot_sfx.json，换算全局时间轴偏移并合成/绑定
   物理音效文件，汇总写入 production/sfx-cues.json 供 Stage 6 FFmpeg 混音消费。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess

import yaml

from engine.ffmpeg_assembler import (
    _escape_drawtext,
    _find_system_fontfile,
    summarize_ffprobe,
)
from engine.fx_library import get_fx_style, recommend_fx_style
from engine.llm_adapter import OpenAICompatibleAdapter, load_llm_config
from engine.state_machine import resolve_production_dir, sha256_file, utc_now_iso


class MotionGraphicsRunnerError(RuntimeError):
    """Stage 4.5 渲染调度失败异常。"""


@dataclass(frozen=True)
class MotionStudioConfig:
    """外部程序化动画渲染器配置。"""

    cli_command: str = ""
    timeout_seconds: int = 180
    source: str = "none"


@dataclass
class MotionShotRenderRecord:
    """单个程序化动画镜头的渲染/缓存结果。"""

    shot_id: str
    beat_id: str
    clip_path: Path
    cache_key: str
    cache_hit: bool
    mode: str  # "external_cli" | "fallback_placeholder" | "dry_run"
    duration_sec: float
    timeline_start_sec: float
    sfx_count: int
    custom_scene_file: Optional[str] = None


@dataclass
class MotionGraphicsPassResult:
    """Stage 4.5 完整调度结果。"""

    manifest_path: Path
    sfx_cues_path: Optional[Path]
    records: List[MotionShotRenderRecord]
    cache_hits: int
    rendered_count: int
    external_cli_used: bool
    total_sfx_cues: int


def _load_yaml_optional(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def load_motion_studio_config(
    workspace_root: Optional[Path] = None,
    workflow_root: Optional[Path] = None,
    env: Optional[Dict[str, str]] = None,
) -> MotionStudioConfig:
    """按优先级加载外部 MotionStudio 配置：
    1. 配置文件 (工作区/全局 runtime/motion-studio.yaml)
    2. 环境变量 VEW_MOTION_STUDIO_CLI
    3. 安装目录同级 motion-studio/cli.mjs
    4. 本机默认位置 D:\\soft\\MotionStudio\\cli.mjs
    """
    environ = env if env is not None else os.environ
    wf = Path(workflow_root).resolve() if workflow_root is not None else Path(__file__).resolve().parent.parent

    cli_cmd = ""
    timeout = 180
    source = "none"

    global_cfg = wf / "runtime" / "motion-studio.yaml"
    if global_cfg.is_file():
        d = _load_yaml_optional(global_cfg)
        if d.get("cli_command"):
            cli_cmd = str(d["cli_command"]).strip()
            source = f"global:{global_cfg}"
        if d.get("timeout_seconds"):
            timeout = int(d["timeout_seconds"])

    if workspace_root is not None:
        ws_cfg = Path(workspace_root).resolve() / "video-workflow" / "runtime" / "motion-studio.yaml"
        if ws_cfg.is_file() and ws_cfg != global_cfg:
            d = _load_yaml_optional(ws_cfg)
            if d.get("cli_command"):
                cli_cmd = str(d["cli_command"]).strip()
                source = f"workspace:{ws_cfg}"
            if d.get("timeout_seconds"):
                timeout = int(d["timeout_seconds"])

    # 环境变量允许覆盖（若显式传入空字符串但未在 yaml 配置则回退自动探测）
    if not cli_cmd:
        env_cli = str(environ.get("VEW_MOTION_STUDIO_CLI") or "").strip()
        if env_cli:
            cli_cmd = env_cli
            source = "env:VEW_MOTION_STUDIO_CLI"
    elif "VEW_MOTION_STUDIO_CLI" in environ and str(environ.get("VEW_MOTION_STUDIO_CLI") or "").strip():
        # 显式非空环境变量在测试/CLI 场景下优先
        cli_cmd = str(environ.get("VEW_MOTION_STUDIO_CLI") or "").strip()
        source = "env:VEW_MOTION_STUDIO_CLI"

    # 若仍未配置且未显式禁用自动探测，按安装同级 -> D:\soft\MotionStudio 自动发现
    disable_auto = str(environ.get("VEW_MOTION_STUDIO_DISABLE_AUTODETECT") or "").strip() == "1"
    if not cli_cmd and not disable_auto:
        for cand_cli in (
            wf.parent / "motion-studio" / "cli.mjs",
            Path(r"D:\soft\MotionStudio\cli.mjs"),
        ):
            if cand_cli.is_file():
                cli_cmd = f'node "{cand_cli}"'
                source = f"autodetect:{cand_cli}"
                break

    return MotionStudioConfig(cli_command=cli_cmd, timeout_seconds=timeout, source=source)


def _split_cli_command(cli_command: str) -> List[str]:
    """安全拆分命令行字符串（兼容 Windows 反斜杠路径与带引号参数）。"""
    parts = shlex.split(cli_command, posix=False)
    cleaned = []
    for p in parts:
        if len(p) >= 2 and ((p[0] == '"' and p[-1] == '"') or (p[0] == "'" and p[-1] == "'")):
            cleaned.append(p[1:-1])
        else:
            cleaned.append(p)
    return cleaned


def _collect_referenced_file_hashes(obj: Any, media_input: Optional[Path]) -> Dict[str, str]:
    """递归扫描 motion_spec.props 中引用的真实截图/图片文件并计算其 SHA256。"""
    hashes: Dict[str, str] = {}

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)
        elif isinstance(node, str):
            val = node.strip()
            if not val or len(val) > 260 or "\n" in val:
                return
            candidates: List[Path] = []
            p = Path(val)
            if p.is_absolute():
                candidates.append(p)
            elif media_input is not None:
                candidates.append(media_input / val)
                # 允许仅传文件名匹配 media_input 下子文件
                if "/" not in val and "\\" not in val and "." in val:
                    for sub in media_input.rglob(val):
                        if sub.is_file():
                            candidates.append(sub)
                            break
            for cand in candidates:
                if cand.is_file():
                    digest = sha256_file(cand)
                    if digest:
                        hashes[val] = digest
                    break

    _walk(obj)
    return dict(sorted(hashes.items()))


def compute_motion_cache_key(
    motion_spec: Dict[str, Any],
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    media_input: Optional[Path],
    renderer_id: str,
) -> str:
    """计算确定性 SHA256 缓存键：motion_spec + 关联截图哈希 + 分辨率/FPS/时长 + 渲染器标识。"""
    ref_hashes = _collect_referenced_file_hashes(motion_spec.get("props") or {}, media_input)
    payload = {
        "schema": 1,
        "renderer_id": renderer_id,
        "width": int(width),
        "height": int(height),
        "fps": round(float(fps), 3),
        "duration_sec": round(float(duration_sec), 3),
        "motion_spec": motion_spec,
        "referenced_files_sha256": ref_hashes,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _compute_shot_timeline_starts(shots: Sequence[Dict[str, Any]]) -> List[float]:
    """按顺序计算每个镜头在主时间轴上的起始时间（考虑 cross_dissolve 叠化偏移）。"""
    starts: List[float] = []
    cur_t = 0.0
    prev_dur = 0.0
    for idx, shot in enumerate(shots):
        dur = float(shot.get("timeline_duration_sec") or shot.get("duration_sec") or 2.0)
        trans_in = str(shot.get("transition_in") or shot.get("transition") or "hard_cut").strip().lower()
        if idx > 0 and trans_in in ("cross_dissolve", "dissolve", "fade"):
            raw_td = float(shot.get("transition_duration_sec") or 0.25)
            td = min(raw_td, max(0.05, min(prev_dur, dur) * 0.4))
            start_t = max(0.0, cur_t - td)
        else:
            start_t = cur_t
        starts.append(round(start_t, 3))
        cur_t = start_t + dur
        prev_dur = dur
    return starts


def _run_subprocess(cmd: Sequence[str], timeout: int) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        list(cmd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise MotionGraphicsRunnerError(
            f"子进程执行失败 (exit={proc.returncode}): {' '.join(cmd)}\nSTDERR:\n{proc.stderr[-1000:]}"
        )
    return proc


def _render_high_contrast_fallback_clip(
    out_path: Path,
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    shot_id: str,
    motion_spec: Dict[str, Any],
) -> None:
    """生成携带 visual_metaphor / camera_rig / headline 元数据的高对比确定性占位片段。"""
    if shutil.which("ffmpeg") is None:
        raise MotionGraphicsRunnerError("未找到 ffmpeg，无法生成 Stage 4.5 降级占位视频")

    lookdev = str(motion_spec.get("lookdev_preset") or "obsidian_neon_dark").lower()
    if "alabaster" in lookdev or "light" in lookdev:
        bg_hex = "#F4F5F7"
        fg_color = "#111827"
        sub_color = "#4B5563"
        accent_hex = "#2563EB@0.65"
    else:
        # 使用深邃蓝黑而非纯黑 #000000，防止误触发黑边检测
        bg_hex = "#0F172A"
        fg_color = "white"
        sub_color = "#38BDF8"
        accent_hex = "#38BDF8@0.55"

    props = motion_spec.get("props") if isinstance(motion_spec.get("props"), dict) else {}
    headline = str(props.get("headline") or props.get("title") or shot_id)
    metaphor = str(motion_spec.get("visual_metaphor") or motion_spec.get("template_id") or "motion_graphic")
    camera_rig = str(motion_spec.get("camera_rig") or "spring_dolly_in")
    stage_container = str(motion_spec.get("stage_container") or "kinetic_headline")

    base_src = f"color=c={bg_hex}:s={width}x{height}:r={fps}:d={duration_sec:.3f}"
    font_opt = _find_system_fontfile()
    font_arg = f":fontfile='{font_opt}'" if font_opt else ""

    h_size = max(32, int(min(width, height) * 0.056))
    m_size = max(20, int(min(width, height) * 0.028))
    tag_line = f"{stage_container} | {camera_rig}"

    vf_text = (
        f"drawbox=x=36:y=36:w={width - 72}:h={height - 72}:color={accent_hex}:t=4,"
        f"drawtext=text='{_escape_drawtext(headline)}'{font_arg}:fontcolor={fg_color}:fontsize={h_size}"
        f":x=(w-text_w)/2:y=(h-text_h)/2-{m_size * 2},"
        f"drawtext=text='{_escape_drawtext(metaphor[:48])}'{font_arg}:fontcolor={sub_color}:fontsize={m_size}"
        f":x=(w-text_w)/2:y=(h-text_h)/2+{m_size},"
        f"drawtext=text='{_escape_drawtext(tag_line)}'{font_arg}:fontcolor={sub_color}:fontsize={max(16, m_size - 4)}"
        f":x=(w-text_w)/2:y=(h-text_h)/2+{m_size * 3},"
        f"format=yuv420p,setsar=1"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-f",
        "lavfi",
        "-i",
        base_src,
        "-vf",
        vf_text,
        "-t",
        f"{duration_sec:.3f}",
        "-r",
        f"{fps}",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(out_path),
    ]
    try:
        _run_subprocess(cmd, timeout=120)
    except MotionGraphicsRunnerError:
        vf_box = (
            f"drawbox=x=36:y=36:w={width - 72}:h={height - 72}:color={accent_hex}:t=6,"
            f"format=yuv420p,setsar=1"
        )
        _run_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-f",
                "lavfi",
                "-i",
                base_src,
                "-vf",
                vf_box,
                "-t",
                f"{duration_sec:.3f}",
                "-r",
                f"{fps}",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(out_path),
            ],
            timeout=120,
        )


def _ensure_synthesized_sfx(sfx_type: str, synth_dir: Path) -> Optional[Path]:
    """为语义音效类型（whoosh / ui_click / bass_drop）合成确定性短物理音效 WAV。"""
    if shutil.which("ffmpeg") is None:
        return None
    norm_type = "".join(ch for ch in sfx_type.lower() if ch.isalnum() or ch == "_") or "sfx"
    synth_dir.mkdir(parents=True, exist_ok=True)
    out_wav = synth_dir / f"{norm_type}.wav"
    if out_wav.is_file() and out_wav.stat().st_size > 1024:
        return out_wav

    if norm_type == "bass_drop":
        src = "sine=frequency=65:sample_rate=48000:duration=0.45"
        af = "afade=t=in:st=0:d=0.02,afade=t=out:st=0.08:d=0.37,volume=-10dB,aformat=channel_layouts=stereo"
    elif norm_type == "ui_click":
        src = "sine=frequency=1800:sample_rate=48000:duration=0.05"
        af = "afade=t=out:st=0.01:d=0.04,volume=-12dB,aformat=channel_layouts=stereo"
    else:  # whoosh 或其他默认扫频过渡音
        src = "anoisesrc=color=pink:sample_rate=48000:duration=0.35"
        af = "bandpass=f=900:width_type=q:w=1.5,afade=t=in:st=0:d=0.12,afade=t=out:st=0.18:d=0.17,volume=-14dB,aformat=channel_layouts=stereo"

    try:
        _run_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-f",
                "lavfi",
                "-i",
                src,
                "-af",
                af,
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            timeout=30,
        )
        return out_wav
    except MotionGraphicsRunnerError:
        return None


def _merge_and_write_sfx_cues(
    production_dir: Path,
    generated_cues: List[Dict[str, Any]],
) -> Optional[Path]:
    """将 Stage 4.5 汇总的音效事件与已有手工条目合并写入 production/sfx-cues.json。"""
    sfx_file = production_dir / "sfx-cues.json"
    manual_cues: List[Dict[str, Any]] = []
    if sfx_file.is_file():
        try:
            existing = json.loads(sfx_file.read_text(encoding="utf-8"))
            raw_list = existing.get("cues") if isinstance(existing, dict) else existing
            if isinstance(raw_list, list):
                manual_cues = [
                    c for c in raw_list if isinstance(c, dict) and c.get("source") != "stage4_5_motion_graphics"
                ]
        except json.JSONDecodeError:
            manual_cues = []

    merged = manual_cues + generated_cues
    if not merged:
        return None

    merged.sort(key=lambda item: float(item.get("start_sec") or 0.0))
    sfx_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "updated_at": utc_now_iso(),
                "cues": merged,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return sfx_file


CRAFT3D_API_SUMMARY = """可用真 3D 组件库（从 "@craft3d" 导入）：
- Scene3DStage({ spec, customScene3D }): 顶层 WebGL <ThreeCanvas> + HDR Bloom/ChromaticAberration/Noise/Vignette + 持续运镜摄影机包装器
- TerrainRadarMesh({ accentColor?, secondaryColor?, elevationScale?, position? }): 3D 线框地形与雷达扫描波着色器网格
- TrajectoryArc3D({ accentColor?, secondaryColor?, routes? }): 3D 空间发光贝塞尔飞线与端点脉冲光环
- ParticleVortex3D({ count?, mode?: "vortex"|"flow_field"|"morph_torus", accentColor?, secondaryColor? }): 1800 颗 AdditiveBlending 三维粒子系统
- SpatialScreen3D({ imageDataUrl?, accentColor?, width3d?, height3d?, focusX?, focusY?, showTelemetryLead?, position?, rotation? }): 无网页边框的 3D 全息屏幕平面 + HUD 遥测引线
- MultiScreenCascade3D({ imageDataUrls, accentColor? }): 3D 弧形多屏瀑布流容器（单镜同时承载 2~4 张产品截图并依次聚焦高亮）
- SpatialTypography3D({ headline?, subtext?, hudCode?, accentColor?, metricValue?, metricSuffix?, metricLabel?, layout? }): 全画幅空间大字与 HUD 标尺层
"""


def _extract_tsx_code(raw_text: str) -> str:
    text = raw_text.strip()
    fence = re.search(r"```(?:tsx|ts|typescript|jsx)?\s*\r?\n(.*?)\r?\n```", text, re.DOTALL | re.IGNORECASE)
    return fence.group(1).strip() if fence else text


def _detect_motion_studio_root(cli_command: str) -> Optional[Path]:
    parts = _split_cli_command(cli_command)
    for part in parts:
        p = Path(part)
        if p.suffix.lower() in (".mjs", ".js", ".ts") and p.is_file():
            return p.parent.resolve()
    return None


def _typecheck_generated_tsx(scene_file: Path, studio_root: Path) -> Tuple[bool, str]:
    """使用 MotionStudio 本地 TypeScript 编译器校验生成的 ShotScene.tsx。"""
    tsc_bin = studio_root / "node_modules" / ".bin" / ("tsc.cmd" if os.name == "nt" else "tsc")
    if not tsc_bin.is_file():
        return True, ""

    tmp_tsconfig = scene_file.parent / "tsconfig.check.json"
    studio_posix = str(studio_root).replace("\\", "/")
    scene_posix = str(scene_file.resolve()).replace("\\", "/")
    cfg = {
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
            },
            "typeRoots": [f"{studio_posix}/node_modules/@types"],
        },
        "files": [scene_posix],
    }
    tmp_tsconfig.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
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
        err_msg = (proc.stdout + "\n" + proc.stderr).strip()
        return False, err_msg[-1500:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _try_generate_custom_shot_scene(
    workspace_root: Path,
    workflow_root: Path,
    shot_id: str,
    motion_spec: Dict[str, Any],
    studio_root: Optional[Path],
    max_retries: int = 2,
) -> Optional[Path]:
    """当配置了可用 LLM 时，按镜生成专属 ShotScene.tsx 并执行 tsc 编译自愈；未配置或失败时平滑降级返回 None。"""
    llm_cfg = load_llm_config(workspace_root=workspace_root, workflow_root=workflow_root)
    scene_mock_file = os.environ.get("VEW_SCENE_LLM_MOCK_FILE", "").strip()
    if not llm_cfg.api_key and not scene_mock_file:
        return None
    if studio_root is None or not studio_root.is_dir():
        return None

    adapter = OpenAICompatibleAdapter(
        config=llm_cfg,
        mock_file=Path(scene_mock_file) if scene_mock_file else None,
    )
    scene_dir = resolve_production_dir(workspace_root) / "generated-scenes" / shot_id
    scene_dir.mkdir(parents=True, exist_ok=True)
    scene_file = scene_dir / "ShotScene.tsx"

    messages = [
        {
            "role": "system",
            "content": (
                "你是 Three.js + Remotion 3D 动效导演。请为单个镜头编写完整的 TypeScript React 组件 `ShotScene.tsx`。\n"
                "规范：\n"
                "1. 必须默认导出 `export default function ShotScene(spec: any)`，渲染 `<Scene3DStage spec={spec} customScene3D={...} />`。\n"
                "2. 禁止出现网页浏览器壳、圆角小卡片、SaaS 落地页元素；必须全画幅三维空间构图。\n"
                "3. 所有动画必须基于 Remotion `useCurrentFrame()` / `spring()`，严禁 `linear` 或静止罚站。\n"
                "4. 仅输出完整 TSX 代码。\n\n"
                + CRAFT3D_API_SUMMARY
            ),
        },
        {
            "role": "user",
            "content": (
                f"请为镜头 `{shot_id}` 生成专属 3D 场景组件 `ShotScene.tsx`，规格如下：\n```json\n"
                + json.dumps(motion_spec, ensure_ascii=False, indent=2)
                + "\n```"
            ),
        },
    ]

    def _compile_validator(raw_text: str) -> Tuple[Optional[Path], List[str]]:
        code = _extract_tsx_code(raw_text)
        if "export default" not in code:
            return None, ["生成的代码缺少 `export default` 组件导出"]
        scene_file.write_text(code + "\n", encoding="utf-8")
        ok, err_text = _typecheck_generated_tsx(scene_file, studio_root)
        if not ok:
            return None, [f"tsc --noEmit 编译失败:\n{err_text}"]
        return scene_file, []

    try:
        res = adapter.chat_with_validation(
            messages=messages,
            validator=_compile_validator,
            max_retries=max_retries,
        )
        return res.parsed
    except Exception:  # noqa: BLE001 - 超限或网络异常时平滑降级到 craft3d 预设组合
        return None


def run_motion_graphics_pass(
    workspace_root: Path,
    workflow_root: Path,
    brief: Dict[str, Any],
    blueprint: Dict[str, Any],
    dry_run: bool = False,
    studio_config: Optional[MotionStudioConfig] = None,
) -> MotionGraphicsPassResult:
    """执行 Stage 4.5 增量缓存渲染调度与音效汇总。"""
    production_dir = resolve_production_dir(workspace_root)
    rendered_dir = production_dir / "rendered-graphics"
    rendered_dir.mkdir(parents=True, exist_ok=True)
    cache_index_path = rendered_dir / ".cache-index.json"
    synth_dir = rendered_dir / "_sfx_synth"

    cache_index: Dict[str, Any] = {}
    if cache_index_path.is_file():
        try:
            loaded = json.loads(cache_index_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cache_index = loaded
        except json.JSONDecodeError:
            cache_index = {}

    cfg = (
        studio_config
        if studio_config is not None
        else load_motion_studio_config(workspace_root=workspace_root, workflow_root=workflow_root)
    )
    use_external = bool(cfg.cli_command) and not dry_run
    renderer_id = f"external:{cfg.cli_command}" if use_external else ("dry_run" if dry_run else "fallback_lavfi_v1")

    fmt = brief.get("format") or {}
    width = int(fmt.get("width") or 1080)
    height = int(fmt.get("height") or 1920)
    fps = float(fmt.get("fps") or 30)
    media_input_str = str((brief.get("media") or {}).get("input") or "").strip()
    media_input = Path(media_input_str).resolve() if media_input_str else None

    all_shots = ((blueprint.get("assembly_plan") or {}).get("shots") or [])
    timeline_starts = _compute_shot_timeline_starts(all_shots)

    records: List[MotionShotRenderRecord] = []
    collected_sfx: List[Dict[str, Any]] = []
    cache_hits = 0
    rendered_count = 0

    for idx, shot in enumerate(all_shots):
        if not isinstance(shot, dict) or shot.get("shot_kind") != "motion_graphic":
            continue

        shot_id = str(shot.get("shot_id") or f"MG-{idx + 1:02d}")
        beat_id = str(shot.get("beat_id") or "")
        duration_sec = float(shot.get("timeline_duration_sec") or shot.get("duration_sec") or 2.0)
        timeline_start = timeline_starts[idx]
        motion_spec = shot.get("motion_spec") or shot.get("motion_graphic_spec") or {}
        if not isinstance(motion_spec, dict):
            motion_spec = {}

        cache_key = compute_motion_cache_key(
            motion_spec=motion_spec,
            width=width,
            height=height,
            fps=fps,
            duration_sec=duration_sec,
            media_input=media_input,
            renderer_id=renderer_id,
        )
        out_clip = rendered_dir / f"{shot_id}.mp4"
        cached_entry = cache_index.get(shot_id) if isinstance(cache_index.get(shot_id), dict) else None
        is_hit = (
            not dry_run
            and cached_entry is not None
            and cached_entry.get("cache_key") == cache_key
            and out_clip.is_file()
            and out_clip.stat().st_size > 1024
        )

        shot_sfx_events: List[Dict[str, Any]] = []
        mode = "dry_run"
        custom_scene_path_str: Optional[str] = None

        if dry_run:
            mode = "dry_run"
        elif is_hit:
            cache_hits += 1
            mode = str(cached_entry.get("mode") or ("external_cli" if use_external else "fallback_placeholder"))
            shot_sfx_events = list(cached_entry.get("sfx_cues") or [])
            custom_scene_path_str = cached_entry.get("custom_scene_file")
        else:
            rendered_count += 1
            if use_external:
                mode = "external_cli"
                spec_path = rendered_dir / f"{shot_id}.spec.json"
                sfx_out_path = rendered_dir / f"{shot_id}.sfx.json"
                # 解析单镜 fx_style 或工作区推荐主风格预设，透传给 MotionStudio
                shot_fx_id = str(
                    motion_spec.get("fx_style")
                    or (brief.get("editing") or {}).get("fx_style_recommended")
                    or (brief.get("editing") or {}).get("fx_style")
                    or "auto"
                ).strip()
                fx_entry = get_fx_style(workflow_root, shot_fx_id)
                if fx_entry is None:
                    proj_ctx = str(((brief.get("content") or {}).get("project_context") or {}).get("summary_text") or "")
                    fx_entry = recommend_fx_style(workflow_root, context_text=proj_ctx, requested_fx_style=shot_fx_id)
                fx_preset = fx_entry.load_preset() if fx_entry is not None else {}
                features_sub = bool((brief.get("features") or {}).get("subtitles", True))
                delivery_burn = (brief.get("delivery") or {}).get("burn_subtitles")
                reserve_sub_zone = features_sub and (True if delivery_burn is None else bool(delivery_burn))
                spec_payload = {
                    "shot_id": shot_id,
                    "beat_id": beat_id,
                    "width": width,
                    "height": height,
                    "fps": fps,
                    "duration_sec": duration_sec,
                    "media_input": str(media_input) if media_input else "",
                    "reserve_subtitle_zone": reserve_sub_zone,
                    "fx_style": fx_entry.style_id if fx_entry is not None else shot_fx_id,
                    "fx_preset": fx_preset,
                    "motion_spec": motion_spec,
                }
                spec_path.write_text(json.dumps(spec_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                studio_root = _detect_motion_studio_root(cfg.cli_command)
                custom_scene_file = _try_generate_custom_shot_scene(
                    workspace_root=workspace_root,
                    workflow_root=workflow_root,
                    shot_id=shot_id,
                    motion_spec=motion_spec,
                    studio_root=studio_root,
                    max_retries=2,
                )
                if custom_scene_file is not None and custom_scene_file.is_file():
                    custom_scene_path_str = str(custom_scene_file)
                cli_parts = _split_cli_command(cfg.cli_command)
                cli_cmd = [
                    *cli_parts,
                    "--spec",
                    str(spec_path),
                    "--out",
                    str(out_clip),
                    "--sfx-out",
                    str(sfx_out_path),
                ]
                if custom_scene_file is not None and custom_scene_file.is_file():
                    cli_cmd += ["--scene-file", str(custom_scene_file)]
                _run_subprocess(cli_cmd, timeout=cfg.timeout_seconds)
                if not out_clip.is_file():
                    raise MotionGraphicsRunnerError(f"外部 MotionStudio CLI 未产出目标文件: {out_clip}")
                # ffprobe 校验外部渲染流
                probe = summarize_ffprobe(out_clip)
                if not probe.get("video_codec") or probe.get("width", 0) <= 0 or probe.get("duration_sec", 0) <= 0:
                    raise MotionGraphicsRunnerError(f"外部渲染产物 ffprobe 校验失败: {probe}")
                if sfx_out_path.is_file():
                    ext_sfx = json.loads(sfx_out_path.read_text(encoding="utf-8"))
                    ext_list = ext_sfx.get("cues") if isinstance(ext_sfx, dict) else ext_sfx
                    if isinstance(ext_list, list):
                        shot_sfx_events.extend(c for c in ext_list if isinstance(c, dict))
            else:
                mode = "fallback_placeholder"
                _render_high_contrast_fallback_clip(
                    out_path=out_clip,
                    width=width,
                    height=height,
                    fps=fps,
                    duration_sec=duration_sec,
                    shot_id=shot_id,
                    motion_spec=motion_spec,
                )

            # 合并 motion_spec.sfx_cues（去重按 type+offset_sec）
            existing_pairs = {
                (str(c.get("type") or ""), round(float(c.get("offset_sec") or 0.0), 3))
                for c in shot_sfx_events
            }
            for cue in (motion_spec.get("sfx_cues") or []):
                if not isinstance(cue, dict):
                    continue
                pair = (str(cue.get("type") or ""), round(float(cue.get("offset_sec") or 0.0), 3))
                if pair not in existing_pairs:
                    shot_sfx_events.append(dict(cue))
                    existing_pairs.add(pair)

            cache_index[shot_id] = {
                "cache_key": cache_key,
                "clip_path": str(out_clip),
                "mode": mode,
                "custom_scene_file": custom_scene_path_str,
                "updated_at": utc_now_iso(),
                "sfx_cues": shot_sfx_events,
            }

        # dry_run 时也提取 motion_spec.sfx_cues 用于清单统计
        if dry_run:
            shot_sfx_events = [dict(c) for c in (motion_spec.get("sfx_cues") or []) if isinstance(c, dict)]

        # 换算全局时间轴 start_sec 并优先绑定内置 runtime/sfx/<type>.wav（缺失时回退合成）
        for cue in shot_sfx_events:
            sfx_type = str(cue.get("type") or "whoosh").strip()
            norm_type = "".join(ch for ch in sfx_type.lower() if ch.isalnum() or ch == "_")
            offset_sec = max(0.0, float(cue.get("offset_sec") or 0.0))
            vol = float(cue.get("volume") if cue.get("volume") is not None else 0.75)
            sfx_path_str = str(cue.get("path") or "").strip()
            if not sfx_path_str and norm_type:
                for base_dir in (
                    workspace_root / "video-workflow" / "runtime" / "sfx",
                    workflow_root / "runtime" / "sfx",
                ):
                    builtin_wav = base_dir / f"{norm_type}.wav"
                    if builtin_wav.is_file():
                        sfx_path_str = str(builtin_wav.resolve())
                        break
            if not sfx_path_str and not dry_run:
                synth_wav = _ensure_synthesized_sfx(sfx_type, synth_dir)
                if synth_wav is not None:
                    sfx_path_str = str(synth_wav)
            collected_sfx.append(
                {
                    "shot_id": shot_id,
                    "type": sfx_type,
                    "start_sec": round(timeline_start + offset_sec, 3),
                    "volume": vol,
                    "path": sfx_path_str,
                    "source": "stage4_5_motion_graphics",
                }
            )

        records.append(
            MotionShotRenderRecord(
                shot_id=shot_id,
                beat_id=beat_id,
                clip_path=out_clip,
                cache_key=cache_key,
                cache_hit=is_hit,
                mode=mode,
                duration_sec=duration_sec,
                timeline_start_sec=timeline_start,
                sfx_count=len(shot_sfx_events),
                custom_scene_file=custom_scene_path_str,
            )
        )

    if not dry_run:
        cache_index_path.write_text(
            json.dumps(cache_index, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    sfx_cues_path = _merge_and_write_sfx_cues(production_dir, collected_sfx) if collected_sfx else None
    manifest_path = production_dir / "motion-graphics-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "executed_at": utc_now_iso(),
                "renderer_id": renderer_id,
                "external_cli_used": use_external,
                "config_source": cfg.source,
                "dry_run": dry_run,
                "cache_hits": cache_hits,
                "rendered_count": rendered_count,
                "total_sfx_cues": len(collected_sfx),
                "sfx_cues_path": str(sfx_cues_path) if sfx_cues_path else None,
                "shots": [
                    {
                        "shot_id": r.shot_id,
                        "beat_id": r.beat_id,
                        "clip_path": str(r.clip_path),
                        "cache_key": r.cache_key,
                        "cache_hit": r.cache_hit,
                        "mode": r.mode,
                        "duration_sec": r.duration_sec,
                        "timeline_start_sec": r.timeline_start_sec,
                        "sfx_count": r.sfx_count,
                        "custom_scene_file": r.custom_scene_file,
                        "custom_scene_generated": bool(r.custom_scene_file),
                    }
                    for r in records
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return MotionGraphicsPassResult(
        manifest_path=manifest_path,
        sfx_cues_path=sfx_cues_path,
        records=records,
        cache_hits=cache_hits,
        rendered_count=rendered_count,
        external_cli_used=use_external,
        total_sfx_cues=len(collected_sfx),
    )
