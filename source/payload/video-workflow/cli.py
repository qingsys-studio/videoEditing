#!/usr/bin/env python3
"""Video Editing Workflow 独立命令行入口（脱离 Cursor IDE）。

仅依赖 Python 3.12 标准库与 PyYAML，提供：
  - list-styles : 列出已安装的 L2 风格包
  - init        : 初始化独立工作区并生成 brief.yaml 与 pipeline-state.json
  - run         : 驱动确定性状态机持续执行（支持 --pause-after / --dry-run）
  - approve     : 放行 WAITING_APPROVAL 审批门禁并继续执行
  - resume      : 从断点或失败阶段恢复执行
  - status      : 查看当前流水线进度与各阶段状态（支持 --json）
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
import argparse
import json
import sys

import yaml

# 确保同目录的 engine/ 包可被直接导入
WORKFLOW_ROOT = Path(__file__).resolve().parent
if str(WORKFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_ROOT))

from engine.fx_library import recommend_fx_style  # noqa: E402
from engine.stage_handlers import detect_media_aspect_recommendation  # noqa: E402
from engine.state_machine import (  # noqa: E402
    PIPELINE_STAGES,
    STATUS_FAILED,
    PipelineStateMachine,
    StateMachineError,
    resolve_production_dir,
)
from engine.style_registry import (  # noqa: E402
    StyleRegistryError,
    discover_styles,
    resolve_style,
)


def _configure_stdio() -> None:
    """在 Windows 终端中尽量确保 UTF-8 正常输出中文。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass


def _resolve_next_output_filename(output_dir: Path, production_id: str) -> str:
    """按项目规范生成防冲突的默认成片文件名：<production_id>_V1.mp4。"""
    idx = 1
    while True:
        candidate = f"{production_id}_V{idx}.mp4"
        if not (output_dir / candidate).exists():
            return candidate
        idx += 1


def _load_brief_template() -> Dict[str, Any]:
    """加载标准 production-brief.yaml 模板作为初始默认值。"""
    tpl_path = WORKFLOW_ROOT / "templates" / "production-brief.yaml"
    if tpl_path.is_file():
        data = yaml.safe_load(tpl_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {
        "version": 1,
        "production": {"id": "", "title": "", "description": ""},
        "editing": {"skill": "", "creative_direction": []},
        "media": {"input": "", "output": ""},
        "format": {"orientation": "vertical", "width": 1080, "height": 1920, "fps": 24},
        "runtime": {"type": "nle", "preferred_backend": "davinci-resolve", "project_name": "", "timeline_name": ""},
        "assets": {
            "voice": {"path": "", "frozen": False},
            "script": {"path": "", "frozen": False},
            "music": {"path": "", "asset_id": "", "frozen": False},
        },
        "features": {
            "subtitles": True,
            "background_music": True,
            "transitions": True,
            "motion_normalization": True,
            "framing": True,
            "color": True,
            "graphics": False,
            "effects": False,
        },
        "content": {
            "language": "zh-CN",
            "factuality_sensitive": True,
            "authority": {"type": "", "path": ""},
            "author_intent": {"global": None, "local": []},
        },
        "production_options": {"review_before_edit": False},
        "output": {"filename": "", "overwrite_existing": False},
        "delivery": {
            "ready": False,
            "subtitle_renderer_route": "",
            "external_ass_style_baseline_id": "",
            "subtitle_series_style_ref": "",
        },
        "notes": "",
    }


def _print_status_human(summary: Dict[str, Any]) -> None:
    prog = summary["progress"]
    print(f"Production ID : {summary['production_id']}")
    print(f"Style         : {summary['style_id']}")
    print(f"Workspace     : {summary['workspace_root']}")
    print(f"Status        : {summary['status']}")
    print(f"Current Stage : {summary['current_stage'] or '-'}")
    if summary.get("awaiting_approval_stage"):
        print(f"Awaiting Gate : {summary['awaiting_approval_stage']}")
    print(f"Progress      : {prog['completed']}/{prog['total']} ({prog['percent']}%)")
    print("")
    print("Stages:")
    for st in summary["stages"]:
        dur = f"{st['duration_ms']}ms" if st["duration_ms"] is not None else "-"
        line = f"  [{st['status']:<9}] {st['name']:<28} ({dur})"
        if st.get("summary"):
            line += f"  {st['summary']}"
        print(line)
    if summary.get("last_error"):
        err = summary["last_error"]
        print("")
        print(f"Last Error    : [{err.get('stage')}] {err.get('error_type')}: {err.get('message')}")


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------
def cmd_list_styles(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve() if args.workspace else None
    styles = discover_styles(workspace_root=ws, workflow_root=WORKFLOW_ROOT)
    summaries = [s.to_summary_dict() for s in styles]

    if args.json:
        print(json.dumps({"styles": summaries}, ensure_ascii=False, indent=2))
        return 0

    if not summaries:
        print("未发现任何已安装的 L2 风格包。")
        return 0

    print(f"共发现 {len(summaries)} 个 L2 风格包：\n")
    for idx, item in enumerate(summaries, start=1):
        print(f"{idx}. {item['display_name']} ({item['style_id']})")
        print(f"   来源 : {item['source_kind']} -> {item['root_dir']}")
        if item.get("core_feeling"):
            print(f"   基调 : {item['core_feeling']}")
        if item.get("typical_duration_hint"):
            print(f"   时长 : {item['typical_duration_hint']}")
        tp = item.get("taste_profile") or {}
        if tp:
            highlights = ", ".join(
                f"{k}={tp[k]}"
                for k in ("naturalism", "cut_density", "music_assertiveness", "graphic_expressiveness")
                if k in tp
            )
            if highlights:
                print(f"   特征 : {highlights}")
    return 0


def _load_project_context(context_arg: str, max_chars: int = 6000) -> Dict[str, Any]:
    """读取 --context 指定的单个产品背景文件或目录内的 Markdown/文本说明。"""
    target = Path(context_arg).resolve()
    if not target.exists():
        raise FileNotFoundError(f"CONTEXT_PATH_NOT_FOUND: 指定的项目背景路径不存在: {target}")

    files: List[Path] = []
    if target.is_file():
        files = [target]
    elif target.is_dir():
        preferred_names = ("product-info.md", "README.md", "readme.md", "overview.md")
        seen: set[str] = set()
        for name in preferred_names:
            cand = target / name
            if cand.is_file():
                files.append(cand)
                seen.add(cand.name.lower())
        for cand in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            if cand.is_file() and cand.suffix.lower() in (".md", ".txt", ".yaml", ".yml"):
                if cand.name.lower() not in seen:
                    files.append(cand)
                    seen.add(cand.name.lower())

    chunks: List[str] = []
    used_files: List[str] = []
    total_len = 0
    for fp in files:
        text = fp.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            continue
        header = f"### {fp.name}\n"
        remaining = max_chars - total_len
        if remaining <= len(header) + 40:
            break
        snippet = text[: remaining - len(header)]
        chunks.append(header + snippet)
        used_files.append(str(fp))
        total_len += len(header) + len(snippet)

    return {
        "source_path": str(target),
        "files": used_files,
        "summary_text": "\n\n".join(chunks),
    }


def cmd_init(args: argparse.Namespace) -> int:
    workspace_root = Path(args.workspace).resolve()
    media_input = Path(args.media).resolve()
    if not media_input.is_dir():
        raise FileNotFoundError(f"INPUT_PATH_NOT_FOUND: 输入素材目录不存在: {media_input}")

    # 校验风格存在（优先独立 styles/，兼容 .cursor/skills/video-editing/）
    style_desc = resolve_style(
        style_id=args.style,
        workspace_root=workspace_root,
        workflow_root=WORKFLOW_ROOT,
    )

    output_dir = Path(args.output).resolve() if args.output else (workspace_root / "output")
    if output_dir == media_input:
        raise ValueError("media.output 不能与 media.input 为同一目录")

    # 校验可选 --script 文件存在性
    script_path: Optional[Path] = None
    if args.script:
        script_path = Path(args.script).resolve()
        if not script_path.is_file():
            raise FileNotFoundError(f"SCRIPT_FILE_NOT_FOUND: 指定的配音稿/字幕文件不存在: {script_path}")

    # 校验可选 --duration 为正数
    target_duration: Optional[float] = None
    if args.duration is not None:
        if args.duration <= 0:
            raise ValueError(f"--duration 必须大于 0，实际为: {args.duration}")
        target_duration = float(args.duration)

    production_dir = resolve_production_dir(workspace_root)
    brief_path = production_dir / "brief.yaml"
    if brief_path.is_file() and not args.force:
        raise StateMachineError(
            f"SINGLE_PRODUCTION_INSTANCE_BOUND: 工作区已存在 {brief_path}（如需重置请显式传入 --force）"
        )

    production_id = (args.production_id or workspace_root.name).strip()
    if not production_id:
        raise ValueError("无法解析有效的 production_id，请通过 --production-id 显式指定")

    production_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    brief = _load_brief_template()
    brief.setdefault("production", {})["id"] = production_id
    if args.goal:
        goal_text = str(args.goal).strip()
        brief["production"]["description"] = goal_text
        brief.setdefault("content", {}).setdefault("author_intent", {})["global"] = goal_text

    brief.setdefault("editing", {})["skill"] = style_desc.style_id
    brief.setdefault("media", {})["input"] = str(media_input)
    brief["media"]["output"] = str(output_dir)

    # 画幅比例映射（默认 auto：按素材宽/竖屏多数自适应决策 16:9 或 9:16）
    aspect = getattr(args, "aspect", None) or "auto"
    fmt = brief.setdefault("format", {})
    if aspect == "auto":
        rec = detect_media_aspect_recommendation(media_input)
        fmt["aspect_mode"] = "auto"
        fmt["orientation"] = rec["orientation"]
        fmt["width"] = rec["width"]
        fmt["height"] = rec["height"]
        fmt["aspect_decision_reason"] = rec["reason"]
    elif aspect == "16:9":
        fmt["aspect_mode"] = "manual"
        fmt["orientation"] = "horizontal"
        fmt["width"] = 1920
        fmt["height"] = 1080
    else:
        fmt["aspect_mode"] = "manual"
        fmt["orientation"] = "vertical"
        fmt["width"] = 1080
        fmt["height"] = 1920

    if target_duration is not None:
        fmt["target_duration_seconds"] = {
            "min": round(max(1.0, target_duration * 0.85), 1),
            "max": round(target_duration * 1.15, 1),
            "target": round(target_duration, 1),
        }

    if script_path is not None:
        brief.setdefault("assets", {}).setdefault("script", {})["path"] = str(script_path)
        brief["assets"]["script"]["frozen"] = True
        brief.setdefault("content", {}).setdefault("authority", {})["type"] = "script"
        brief["content"]["authority"]["path"] = str(script_path)

    context_text = ""
    if getattr(args, "context", None):
        ctx_bundle = _load_project_context(args.context)
        brief.setdefault("content", {})["project_context"] = ctx_bundle
        context_text = str(ctx_bundle.get("summary_text") or "")

    # 场景特效风格（默认 auto：根据项目背景推荐主风格，同时允许规划器单镜混搭）
    fx_style_arg = str(getattr(args, "fx_style", None) or "auto").strip()
    brief["editing"]["fx_style"] = fx_style_arg
    fx_rec = recommend_fx_style(
        WORKFLOW_ROOT,
        context_text=f"{args.goal or ''} {context_text}",
        requested_fx_style=fx_style_arg,
    )
    if fx_rec is not None:
        brief["editing"]["fx_style_recommended"] = fx_rec.style_id

    # 底部字幕烧录开关（默认 true，允许在纯大字宣发片中显式关闭）
    burn_sub_raw = str(getattr(args, "burn_subtitles", "true") or "true").strip().lower()
    burn_subtitles = burn_sub_raw not in ("false", "0", "no", "off")
    brief.setdefault("features", {})["subtitles"] = burn_subtitles

    brief.setdefault("output", {})["filename"] = _resolve_next_output_filename(output_dir, production_id)
    brief["output"]["overwrite_existing"] = False
    # 后端路由配置（独立模式默认 ffmpeg）
    backend = args.backend or "ffmpeg"
    delivery = brief.setdefault("delivery", {})
    delivery["backend"] = backend
    delivery["burn_subtitles"] = burn_subtitles
    if backend == "ffmpeg":
        brief.setdefault("runtime", {})["type"] = "ffmpeg"
        brief["runtime"]["preferred_backend"] = "ffmpeg-standalone"
        delivery["ready"] = True
    else:
        delivery["ready"] = False

    brief_path.write_text(
        yaml.safe_dump(brief, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    sm = PipelineStateMachine(workspace_root=workspace_root, workflow_root=WORKFLOW_ROOT)
    state = sm.initialize_state(
        production_id=production_id,
        style_id=style_desc.style_id,
        overwrite=bool(args.force),
    )

    result = {
        "initialized": True,
        "production_id": production_id,
        "style_id": style_desc.style_id,
        "style_source_kind": style_desc.source_kind,
        "workspace_root": str(workspace_root),
        "brief_path": str(brief_path),
        "state_path": str(sm.state_path),
        "status": state["status"],
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"已初始化独立工作区: {workspace_root}")
        print(f"  Production ID : {production_id}")
        print(f"  Style         : {style_desc.display_name} ({style_desc.style_id})")
        print(f"  Brief         : {brief_path}")
        print(f"  State         : {sm.state_path}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    sm = PipelineStateMachine(
        workspace_root=Path(args.workspace).resolve(),
        workflow_root=WORKFLOW_ROOT,
    )
    state = sm.run(pause_after=args.pause_after, dry_run=bool(args.dry_run))
    summary = sm.get_status_summary()
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        _print_status_human(summary)
    return 1 if state["status"] == STATUS_FAILED else 0


def cmd_approve(args: argparse.Namespace) -> int:
    sm = PipelineStateMachine(
        workspace_root=Path(args.workspace).resolve(),
        workflow_root=WORKFLOW_ROOT,
    )
    dry_run_opt: Optional[bool] = True if args.dry_run else None
    state = sm.approve(
        pause_after=args.pause_after,
        dry_run=dry_run_opt,
        note=args.note or "",
    )
    summary = sm.get_status_summary()
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        _print_status_human(summary)
    return 1 if state["status"] == STATUS_FAILED else 0


def cmd_resume(args: argparse.Namespace) -> int:
    sm = PipelineStateMachine(
        workspace_root=Path(args.workspace).resolve(),
        workflow_root=WORKFLOW_ROOT,
    )
    dry_run_opt: Optional[bool] = True if args.dry_run else None
    state = sm.resume(
        pause_after=args.pause_after,
        dry_run=dry_run_opt,
    )
    summary = sm.get_status_summary()
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        _print_status_human(summary)
    return 1 if state["status"] == STATUS_FAILED else 0


def cmd_status(args: argparse.Namespace) -> int:
    sm = PipelineStateMachine(
        workspace_root=Path(args.workspace).resolve(),
        workflow_root=WORKFLOW_ROOT,
    )
    summary = sm.get_status_summary()
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        _print_status_human(summary)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from engine.server import run_studio_server

    default_ws = Path(args.workspace).resolve() if args.workspace else None
    return run_studio_server(
        workflow_root=WORKFLOW_ROOT,
        host=args.host,
        port=int(args.port),
        default_workspace=default_ws,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Video Editing Workflow 独立编排引擎 CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # list-styles
    p_list = sub.add_parser("list-styles", help="列出所有已安装的 L2 风格包")
    p_list.add_argument("--workspace", help="可选：指定工作区路径以优先读取工作区内 styles/")
    p_list.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_list.set_defaults(func=cmd_list_styles)

    # init
    p_init = sub.add_parser("init", help="初始化独立工作区并生成 brief.yaml 与 pipeline-state.json")
    p_init.add_argument("--workspace", required=True, help="目标生产工作区目录")
    p_init.add_argument("--style", required=True, help="L2 风格 ID（如 observational-info-short）")
    p_init.add_argument("--media", required=True, help="输入素材目录路径")
    p_init.add_argument("--output", help="可选：成片输出目录（默认为 <workspace>/output）")
    p_init.add_argument("--production-id", help="可选：生产编号（默认为工作区目录名）")
    p_init.add_argument("--goal", help="可选：本次视频的核心主题或产品宣发卖点描述")
    p_init.add_argument("--context", help="可选：项目背景文档或目录路径（如 README.md / product-info.md）")
    p_init.add_argument("--script", help="可选：配音稿/字幕文本文件路径（校验存在性并绑定为冻结文稿）")
    p_init.add_argument("--duration", type=float, help="可选：目标成片时长软参考（秒，如 30、60）")
    p_init.add_argument(
        "--aspect",
        choices=("auto", "9:16", "16:9"),
        default="auto",
        help="可选：目标画幅比例（默认 auto，按素材宽高比自动锁定 16:9 或 9:16）",
    )
    p_init.add_argument(
        "--fx-style",
        default="auto",
        help="可选：场景特效风格（auto | fx-library 风格ID | 自然语言混搭描述）",
    )
    p_init.add_argument(
        "--burn-subtitles",
        choices=("true", "false"),
        default="true",
        help="可选：是否在成片底部烧录字幕（默认 true，纯大字宣发片可设为 false）",
    )
    p_init.add_argument(
        "--backend",
        choices=("ffmpeg", "resolve"),
        default="ffmpeg",
        help="可选：装配与渲染后端（独立模式默认 ffmpeg，可选 resolve）",
    )
    p_init.add_argument("--force", action="store_true", help="强制覆盖已有初始化文件")
    p_init.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_init.set_defaults(func=cmd_init)

    # run
    p_run = sub.add_parser("run", help="驱动状态机持续执行")
    p_run.add_argument("--workspace", required=True, help="目标生产工作区目录")
    p_run.add_argument(
        "--pause-after",
        choices=PIPELINE_STAGES,
        default=None,
        help="在指定阶段完成后挂起等待审批（如 stage2_blueprint）",
    )
    p_run.add_argument("--dry-run", action="store_true", help="演练模式（跳过外部渲染/生成占位蓝图）")
    p_run.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_run.set_defaults(func=cmd_run)

    # approve
    p_approve = sub.add_parser("approve", help="放行 WAITING_APPROVAL 门禁并继续执行")
    p_approve.add_argument("--workspace", required=True, help="目标生产工作区目录")
    p_approve.add_argument(
        "--pause-after",
        choices=PIPELINE_STAGES,
        default=None,
        help="可选：放行后在后续某阶段再次挂起",
    )
    p_approve.add_argument("--dry-run", action="store_true", help="显式启用 dry-run 模式")
    p_approve.add_argument("--note", default="", help="可选：审批备注")
    p_approve.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_approve.set_defaults(func=cmd_approve)

    # resume
    p_resume = sub.add_parser("resume", help="从断点或失败节点恢复执行")
    p_resume.add_argument("--workspace", required=True, help="目标生产工作区目录")
    p_resume.add_argument(
        "--pause-after",
        choices=PIPELINE_STAGES,
        default=None,
        help="可选：覆盖恢复后的挂起阶段设置",
    )
    p_resume.add_argument("--dry-run", action="store_true", help="显式启用 dry-run 模式")
    p_resume.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_resume.set_defaults(func=cmd_resume)

    # status
    p_status = sub.add_parser("status", help="输出当前流水线进度与各阶段状态")
    p_status.add_argument("--workspace", required=True, help="目标生产工作区目录")
    p_status.add_argument("--json", action="store_true", help="以 JSON 格式输出（供桌面端消费）")
    p_status.set_defaults(func=cmd_status)

    # serve
    p_serve = sub.add_parser("serve", help="启动本地 HTTP + SSE 导演台服务桥")
    p_serve.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    p_serve.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    p_serve.add_argument("--workspace", help="可选：默认打开的生产工作区目录")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (StateMachineError, StyleRegistryError, FileNotFoundError, ValueError) as exc:
        if getattr(args, "json", False):
            print(
                json.dumps(
                    {"error": type(exc).__name__, "message": str(exc)},
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
