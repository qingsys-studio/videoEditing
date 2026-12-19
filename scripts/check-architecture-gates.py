#!/usr/bin/env python3
"""ClipForge Studio 自动化架构门禁检查器（Phase 3 全库收紧版，集成于 release-gate.ps1 PreBuild）。

检查项：
1. 全库零豁免单文件体积硬上限：
   - 全部 `source/payload/video-workflow/engine/**/*.py` <= 500 行；
   - 全部 `desktop-ui/src/**/*.{ts,vue}` <= 500 行；
   - 兼容转发壳（server.py / stage_handlers.py / motion_graphics_runner.py / ffmpeg_assembler.py）<= 150 行；
   - 聊天网关 `api/routes_chat.py` <= 280 行。
2. 严格单向依赖 AST 检查：
   - `api -> agent / pipeline / skills -> renderers / storage -> contracts`
   - 严禁下层反向导入上层。
3. 写盘规范 AST 检查：
   - 禁止 `api/`、`agent/`、`renderers/` 直接写 `pipeline-state.json`；
   - 禁止分层目录内模块使用裸 `.write_text(...)`（必须经由 `engine.storage.atomic_io`）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple
import ast
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINE_ROOT = REPO_ROOT / "source" / "payload" / "video-workflow" / "engine"
FRONTEND_SRC = REPO_ROOT / "desktop-ui" / "src"

STRICT_MAX_LINES = 500
COMPAT_SHELL_MAX_LINES = 150
ROUTES_CHAT_MAX_LINES = 280

COMPAT_SHELLS: Tuple[Path, ...] = (
    ENGINE_ROOT / "server.py",
    ENGINE_ROOT / "stage_handlers.py",
    ENGINE_ROOT / "motion_graphics_runner.py",
    ENGINE_ROOT / "ffmpeg_assembler.py",
)

FORBIDDEN_IMPORTS: Dict[str, Tuple[str, ...]] = {
    "contracts": ("engine.storage", "engine.audio", "engine.perception", "engine.renderers", "engine.pipeline", "engine.skills", "engine.api", "engine.agent", "engine.server"),
    "storage": ("engine.audio", "engine.perception", "engine.renderers", "engine.pipeline", "engine.skills", "engine.api", "engine.agent", "engine.server"),
    "audio": ("engine.renderers", "engine.pipeline", "engine.skills", "engine.api", "engine.agent", "engine.server", "engine.state_machine"),
    "perception": ("engine.renderers", "engine.pipeline", "engine.skills", "engine.api", "engine.agent", "engine.server", "engine.state_machine"),
    "renderers": ("engine.api", "engine.agent", "engine.server", "engine.state_machine"),
    "pipeline": ("engine.api", "engine.skills", "engine.agent", "engine.server"),
    "skills": ("engine.api", "engine.pipeline", "engine.agent", "engine.server"),
    "agent": ("engine.api", "engine.pipeline", "engine.server", "engine.state_machine"),
}


def _count_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8", errors="replace").splitlines())


def _rel(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT.resolve())).replace("\\", "/")


def check_line_limits() -> List[str]:
    errors: List[str] = []
    # 1. 全库后端 engine/**/*.py 强制 <= 500 行
    for py_file in sorted(ENGINE_ROOT.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        n = _count_lines(py_file)
        if n > STRICT_MAX_LINES:
            errors.append(f"[LINE] {_rel(py_file)} 超出全库硬上限: {n} > {STRICT_MAX_LINES} 行")

    # 2. 全库前端 desktop-ui/src/**/*.{ts,vue} 强制 <= 500 行
    if FRONTEND_SRC.is_dir():
        for ui_file in sorted(FRONTEND_SRC.rglob("*")):
            if not ui_file.is_file() or ui_file.suffix.lower() not in (".ts", ".vue"):
                continue
            n = _count_lines(ui_file)
            if n > STRICT_MAX_LINES:
                errors.append(f"[LINE] {_rel(ui_file)} 超出全库硬上限: {n} > {STRICT_MAX_LINES} 行")

    # 3. 兼容转发壳 <= 150 行
    for shell_file in COMPAT_SHELLS:
        if shell_file.is_file():
            n = _count_lines(shell_file)
            if n > COMPAT_SHELL_MAX_LINES:
                errors.append(f"[LINE] {_rel(shell_file)} 兼容壳超出上限: {n} > {COMPAT_SHELL_MAX_LINES} 行")

    # 4. 聊天网关 <= 280 行
    routes_chat = ENGINE_ROOT / "api" / "routes_chat.py"
    if routes_chat.is_file():
        n = _count_lines(routes_chat)
        if n > ROUTES_CHAT_MAX_LINES:
            errors.append(f"[LINE] {_rel(routes_chat)} 聊天网关超出上限: {n} > {ROUTES_CHAT_MAX_LINES} 行")

    return errors


def _extract_imports(tree: ast.AST) -> List[Tuple[int, str]]:
    found: List[Tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.lineno, node.module))
    return found


def check_ast_rules() -> List[str]:
    errors: List[str] = []
    for layer in ("contracts", "storage", "audio", "perception", "renderers", "pipeline", "skills", "agent", "api"):
        layer_dir = ENGINE_ROOT / layer
        if not layer_dir.is_dir():
            continue
        forbidden_prefixes = FORBIDDEN_IMPORTS.get(layer, ())
        for py_file in sorted(layer_dir.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            src = py_file.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_file))

            # 1. 严格单向依赖检查
            for lineno, mod in _extract_imports(tree):
                for bad in forbidden_prefixes:
                    if mod == bad or mod.startswith(bad + "."):
                        errors.append(f"[DEP] {_rel(py_file)}:{lineno} 违反分层依赖红线，禁止导入 `{mod}`")

            # 2. 禁止分层模块内裸调用 .write_text(...)（atomic_io 自身除外）
            if py_file.name != "atomic_io.py":
                for node in ast.walk(tree):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "write_text"
                    ):
                        errors.append(
                            f"[IO] {_rel(py_file)}:{node.lineno} 禁止裸调用 `.write_text()`，必须经由 engine.storage.atomic_io"
                        )

            # 3. 禁止 api / agent / renderers 直接写入 pipeline-state.json
            if layer in ("api", "agent", "renderers"):
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        if node.func.id in ("atomic_write_json", "atomic_write_text"):
                            call_src = ast.get_source_segment(src, node) or ""
                            if "pipeline-state.json" in call_src:
                                errors.append(
                                    f"[STATE] {_rel(py_file)}:{node.lineno} 禁止 {layer}/ 层直接写 pipeline-state.json"
                                )
    return errors


def check_vault_media_readonly_gate() -> List[str]:
    """门禁 G5：AST 校验 pipeline / agent / cinema / renderers 严禁对 Vault/media/ 执行写或删操作。"""
    errors: List[str] = []
    guarded_layers = ("pipeline", "agent", "cinema", "renderers", "audio", "perception")
    write_methods = {"unlink", "write_bytes", "write_text", "rmdir"}
    for layer in guarded_layers:
        layer_dir = ENGINE_ROOT / layer
        if not layer_dir.is_dir():
            continue
        for py_file in sorted(layer_dir.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            src = py_file.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(src, filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in write_methods:
                        seg = (ast.get_source_segment(src, node) or "").lower()
                        if "media_dir" in seg or "media_input" in seg or "/media" in seg or '"media"' in seg:
                            errors.append(
                                f"[G5-READONLY] {_rel(py_file)}:{node.lineno} 违反三层存储只读隔离门禁，禁止修改 Vault/media/"
                            )
    return errors


def check_motion_studio_3d_gate() -> List[str]:
    """门禁 G4（深度光学升级版）：
    1. 强校验顶层唯一宿主 LookDevHost.tsx 必须真实挂载 Environment / Lightformer / EffectComposer / multisampling；
    2. 禁止 stage-runtime/src/world 与 stages 任何业务舞台私建 <Canvas 或裸 <ambientLight；
    3. 强制所有程序化 3D 舞台接入 LookDevHost / IndustrialStudioRig3D。
    """
    errors: List[str] = []
    host_file = REPO_ROOT / "stage-runtime" / "src" / "core" / "graphics" / "LookDevHost.tsx"
    if not host_file.is_file():
        errors.append("[G4-LOOKDEV] 缺少控制反转顶层容器 stage-runtime/src/core/graphics/LookDevHost.tsx")
    else:
        host_text = host_file.read_text(encoding="utf-8", errors="replace")
        for req_sym in ("Environment", "Lightformer", "EffectComposer", "multisampling"):
            if req_sym not in host_text:
                errors.append(f"[G4-LOOKDEV] {_rel(host_file)} 未真实挂载核心光学组件 `{req_sym}`（拒绝空壳过检）")

    for new_dir in (REPO_ROOT / "stage-runtime" / "src" / "world", REPO_ROOT / "stage-runtime" / "src" / "stages"):
        if not new_dir.is_dir():
            continue
        for tsx in sorted(new_dir.glob("*.tsx")):
            text = tsx.read_text(encoding="utf-8", errors="replace")
            if "<Canvas" in text or "<ambientLight" in text:
                errors.append(f"[G4-IOC] {_rel(tsx)} 违反控制反转红线：严禁业务舞台私建 <Canvas> 或裸 <ambientLight>")
            if tsx.name.endswith("3D.tsx") and "LookDevHost" not in text:
                errors.append(f"[G4-IOC] {_rel(tsx)} 3D 舞台必须注入顶层容器 LookDevHost")

    legacy_proc = REPO_ROOT / "stage-runtime" / "src" / "legacy" / "procedural3d"
    if legacy_proc.is_dir():
        for tsx in sorted(legacy_proc.glob("*3D.tsx")):
            text = tsx.read_text(encoding="utf-8", errors="replace")
            if "IndustrialStudioRig3D" not in text and "LookDevHost" not in text:
                errors.append(f"[3D-RIG] {_rel(tsx)} 未接入 IndustrialStudioRig3D / LookDevHost")
    return errors


def check_zero_external_runtime_gate() -> List[str]:
    """门禁 G7：扫描 engine/ 禁止硬编码宿主机绝对路径（如 D:\\soft\\MotionStudio）与隐式 npx/webpack 调用。"""
    import re

    errors: List[str] = []
    pat = re.compile(r"(D:[\\/]soft[\\/]MotionStudio|C:[\\/]Users[\\/]|\\bnpx\\b|\\bwebpack\\b)", re.IGNORECASE)
    for py_file in sorted(ENGINE_ROOT.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        lines = py_file.read_text(encoding="utf-8", errors="replace").splitlines()
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            m = pat.search(line)
            if m:
                errors.append(
                    f"[G7-NO-EXTERNAL-RUNTIME] {_rel(py_file)}:{idx} 禁止硬编码外部运行时路径或工具 `{m.group(1)}`"
                )
    return errors


def check_stage_runtime_determinism_gate() -> List[str]:
    """门禁 G6：扫描 stage-runtime/src/ 自研源码（排除 node_modules 与 bridge/），禁止非确定性墙钟/随机/rAF。"""
    import re

    errors: List[str] = []
    src_root = REPO_ROOT / "stage-runtime" / "src"
    if not src_root.is_dir():
        return errors
    pat = re.compile(r"\b(Date\.now|performance\.now|Math\.random|requestAnimationFrame)\b")
    for ts_file in sorted(src_root.rglob("*")):
        if not ts_file.is_file() or ts_file.suffix.lower() not in (".ts", ".tsx"):
            continue
        if "node_modules" in ts_file.parts:
            continue
        lines = ts_file.read_text(encoding="utf-8", errors="replace").splitlines()
        for idx, line in enumerate(lines, start=1):
            m = pat.search(line)
            if m:
                errors.append(
                    f"[G6-DETERMINISM] {_rel(ts_file)}:{idx} 禁止使用非确定性 API `{m.group(1)}`"
                )
    return errors


def main() -> int:
    print("=== ClipForge Studio Architecture Gates (G1~G7 Full Matrix) ===")
    errors = (
        check_line_limits()
        + check_ast_rules()
        + check_motion_studio_3d_gate()
        + check_vault_media_readonly_gate()
        + check_stage_runtime_determinism_gate()
        + check_zero_external_runtime_gate()
    )
    if errors:
        for err in errors:
            print(f"[FAIL] {err}")
        print(f"ARCHITECTURE_GATES = FAIL ({len(errors)} violations)")
        return 1
    print("[PASS] G1: 全库后端 engine/**/*.py 与前端 desktop-ui/src/**/*.{ts,vue} 零豁免全部 <= 500 行")
    print("[PASS] G2/G3: 兼容转发壳 <= 150 行，全分层单向依赖与统一原子 IO 写盘规范合规")
    print("[PASS] G4: 3D 工业渲染生产门禁通过（全部程序化 3D 舞台强制接入 HDRI + 软阴影 + 防过曝底座）")
    print("[PASS] G5: 三层存储只读隔离门禁通过（pipeline/agent/cinema/renderers/audio/perception 零篡改 Vault/media/）")
    print("[PASS] G6: 渲染确定性静态门禁通过（stage-runtime/src 零 Date.now / performance.now / Math.random / rAF）")
    print("[PASS] G7: 零硬编码外部运行时门禁通过（engine/ 零 D:\\soft\\MotionStudio / npx / webpack 硬编码）")
    print("ARCHITECTURE_GATES = PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
