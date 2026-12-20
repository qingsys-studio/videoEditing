"""HTTP / SSE 协议层请求处理器：薄路由分发、CORS、Range 媒体流与 SSE 长连接。"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse
import json
import mimetypes
import queue
import re

from engine.api.app import StudioAppContext
from engine.api.routes_assets_io import handle_export_asset, handle_import_asset
from engine.api.routes_audio import (
    get_asset_library,
    preview_voice_preset,
    save_library_dirs,
    upload_custom_bgm,
    upload_human_voice,
)
from engine.api.routes_vault import handle_delete_three_vault, handle_import_three_vault, handle_list_three_vault
from engine.api.routes_chat import (
    abort_director_chat,
    clear_chat_history,
    confirm_proposal,
    handle_director_chat,
    reject_proposal,
    stream_director_chat,
    truncate_chat_history,
)
from engine.api.routes_pipeline import (
    cancel_pipeline,
    refine_single_shot,
    rerender_single_shot,
    save_blueprint,
    start_pipeline_async,
)
from engine.api.routes_project_quick import quick_create_project, upload_workspace_media
from engine.api.routes_vault_campaign import (
    get_vault_overview,
    handle_create_campaign,
    handle_migrate_vault,
    handle_switch_campaign,
)
from engine.api.routes_stage_runtime import read_stage_runtime_asset
from engine.api.routes_settings import get_health, get_settings, save_settings, test_llm_connection
from engine.api.routes_skills import (
    handle_export_fx,
    handle_export_narrative,
    handle_import_fx,
    handle_import_narrative,
    handle_list_narrative_files,
    handle_save_fx,
    handle_save_narrative_file,
    list_all_skills,
)
from engine.api.routes_workspace import (
    get_workspace_context,
    get_workspace_snapshot,
    is_path_in_media_whitelist,
    open_or_update_workspace,
    reaudit_media_assets,
    save_media_note,
    save_workspace_context,
)
from engine.contracts.run_models import CommandRejectedError, StateMachineError


def build_http_handler(ctx: StudioAppContext) -> type[BaseHTTPRequestHandler]:
    """构造绑定 StudioAppContext 的 HTTP 请求处理器类。"""

    class StudioHTTPHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
            self.send_header("Access-Control-Expose-Headers", "Content-Range, Accept-Ranges, Content-Length")

        def _send_json(self, status: HTTPStatus, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            if not raw.strip():
                return {}
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _handle_media_stream(self, query: Dict[str, List[str]]) -> None:
            raw_path = (query.get("path") or [""])[0].strip()
            if not raw_path:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "缺少 path 参数"})
                return
            target = Path(raw_path)
            if not target.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"文件不存在: {raw_path}"})
                return
            if not is_path_in_media_whitelist(ctx, target):
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "禁止访问白名单目录之外的文件"})
                return

            file_size = target.stat().st_size
            ctype, _ = mimetypes.guess_type(str(target))
            if not ctype:
                ctype = "video/mp4" if target.suffix.lower() == ".mp4" else "application/octet-stream"

            range_hdr = self.headers.get("Range")
            start, end, status = 0, max(0, file_size - 1), HTTPStatus.OK
            if range_hdr and file_size > 0:
                m = re.match(r"bytes=(\d*)-(\d*)", range_hdr.strip())
                if m:
                    s_str, e_str = m.group(1), m.group(2)
                    start = int(s_str) if s_str else max(0, file_size - int(e_str or 0))
                    end = int(e_str) if e_str else file_size - 1
                    end = min(end, file_size - 1)
                    if start > end or start >= file_size:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self._send_cors_headers()
                        self.send_header("Content-Range", f"bytes */{file_size}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    status = HTTPStatus.PARTIAL_CONTENT

            content_len = (end - start + 1) if file_size > 0 else 0
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-cache")
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.send_header("Content-Length", str(content_len))
            self.end_headers()

            if content_len > 0:
                with target.open("rb") as fh:
                    fh.seek(start)
                    remaining = content_len
                    while remaining > 0:
                        chunk = fh.read(min(65536, remaining))
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            break
                        remaining -= len(chunk)

        def _handle_sse_events(self) -> None:
            self.send_response(HTTPStatus.OK)
            self._send_cors_headers()
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            q = ctx.event_bus.subscribe()
            try:
                snap = get_workspace_snapshot(ctx)
                init_payload = {
                    "opened": snap["opened"],
                    "pipeline_running": snap["pipeline_running"],
                    "run_id": snap.get("run_id", ""),
                    "state_rev": snap.get("state_rev", 0),
                }
                self.wfile.write(f"event: connected\ndata: {json.dumps(init_payload, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()
                while True:
                    try:
                        item = q.get(timeout=15.0)
                        msg = f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"
                        self.wfile.write(msg.encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                ctx.event_bus.unsubscribe(q)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = parse_qs(parsed.query)
            try:
                if path == "/api/health":
                    self._send_json(HTTPStatus.OK, get_health(ctx))
                elif path == "/api/settings":
                    self._send_json(HTTPStatus.OK, get_settings(ctx))
                elif path == "/api/workspace":
                    self._send_json(HTTPStatus.OK, get_workspace_snapshot(ctx))
                elif path == "/api/workspace/context":
                    self._send_json(HTTPStatus.OK, get_workspace_context(ctx))
                elif path == "/api/vault":
                    self._send_json(HTTPStatus.OK, get_vault_overview(ctx))
                elif path == "/api/skills":
                    self._send_json(HTTPStatus.OK, list_all_skills(ctx))
                elif path == "/api/assets/library":
                    self._send_json(HTTPStatus.OK, get_asset_library(ctx))
                elif path == "/api/assets/export":
                    atype = (query.get("type") or [""])[0].strip()
                    aid = (query.get("id") or [""])[0].strip()
                    self._send_json(HTTPStatus.OK, handle_export_asset(ctx, atype, aid))
                elif path == "/api/three-vault":
                    self._send_json(HTTPStatus.OK, handle_list_three_vault(ctx))
                elif path.startswith("/api/skills/fx/") and path.endswith("/export"):
                    sid = path[len("/api/skills/fx/") : -len("/export")].strip("/")
                    self._send_json(HTTPStatus.OK, handle_export_fx(ctx, sid))
                elif path.startswith("/api/styles/") and path.endswith("/files"):
                    sid = path[len("/api/styles/") : -len("/files")].strip("/")
                    self._send_json(HTTPStatus.OK, handle_list_narrative_files(ctx, sid))
                elif path.startswith("/api/styles/") and path.endswith("/export"):
                    sid = path[len("/api/styles/") : -len("/export")].strip("/")
                    self._send_json(HTTPStatus.OK, handle_export_narrative(ctx, sid))
                elif path == "/api/media/stream":
                    self._handle_media_stream(query)
                elif path == "/api/pipeline/events":
                    self._handle_sse_events()
                elif path == "/stage-runtime" or path.startswith("/stage-runtime/"):
                    asset = read_stage_runtime_asset(path)
                    if asset is None:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "stage-runtime 静态资源未构建或不存在"})
                    else:
                        data, ctype = asset
                        self.send_response(HTTPStatus.OK)
                        self._send_cors_headers()
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                payload = self._read_json_body()
                if path.startswith("/api/styles/") and path.endswith("/file"):
                    sid = path[len("/api/styles/") : -len("/file")].strip("/")
                    res = handle_save_narrative_file(
                        ctx,
                        style_id=sid,
                        rel_path=str(payload.get("rel_path") or ""),
                        content=str(payload.get("content") or ""),
                    )
                    self._send_json(HTTPStatus.OK, res)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except (ValueError, FileNotFoundError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                payload = self._read_json_body()
                if path == "/api/workspace/open":
                    self._send_json(HTTPStatus.OK, open_or_update_workspace(ctx, payload))
                elif path == "/api/workspace/quick-create":
                    self._send_json(HTTPStatus.OK, quick_create_project(ctx, payload))
                elif path == "/api/workspace/upload-media":
                    self._send_json(HTTPStatus.OK, upload_workspace_media(ctx, payload))
                elif path == "/api/vault/campaigns":
                    self._send_json(HTTPStatus.OK, handle_create_campaign(ctx, payload))
                elif path == "/api/vault/campaigns/switch":
                    self._send_json(HTTPStatus.OK, handle_switch_campaign(ctx, payload))
                elif path == "/api/vault/migrate":
                    self._send_json(HTTPStatus.OK, handle_migrate_vault(ctx))
                elif path == "/api/workspace/context":
                    self._send_json(HTTPStatus.OK, save_workspace_context(ctx, payload))
                elif path == "/api/media/note":
                    self._send_json(HTTPStatus.OK, save_media_note(ctx, payload))
                elif path == "/api/media/reaudit":
                    self._send_json(HTTPStatus.OK, reaudit_media_assets(ctx, ignore_cache=bool(payload.get("ignore_cache", True))))
                elif path == "/api/chat/clear":
                    self._send_json(HTTPStatus.OK, clear_chat_history(ctx))
                elif path == "/api/chat/abort":
                    self._send_json(HTTPStatus.OK, abort_director_chat(ctx, str(payload.get("stream_id") or "")))
                elif path == "/api/chat/truncate":
                    self._send_json(HTTPStatus.OK, truncate_chat_history(ctx, str(payload.get("message_id") or "")))
                elif path.startswith("/api/chat/proposals/") and path.endswith("/confirm"):
                    pid = path[len("/api/chat/proposals/") : -len("/confirm")].strip("/")
                    self._send_json(HTTPStatus.OK, confirm_proposal(ctx, pid, dry_run=bool(payload.get("dry_run", False))))
                elif path.startswith("/api/chat/proposals/") and path.endswith("/reject"):
                    pid = path[len("/api/chat/proposals/") : -len("/reject")].strip("/")
                    self._send_json(HTTPStatus.OK, reject_proposal(ctx, pid))
                elif path == "/api/chat/stream":
                    self.send_response(HTTPStatus.OK)
                    self._send_cors_headers()
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True
                    for ev in stream_director_chat(
                        ctx,
                        str(payload.get("message") or ""),
                        stream_id=str(payload.get("stream_id") or "") or None,
                    ):
                        line = f"event: {ev['event']}\ndata: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"
                        try:
                            self.wfile.write(line.encode("utf-8"))
                            self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                            break
                elif path == "/api/pipeline/cancel":
                    self._send_json(HTTPStatus.OK, cancel_pipeline(ctx))
                elif path == "/api/settings":
                    self._send_json(HTTPStatus.OK, save_settings(ctx, payload))
                elif path == "/api/settings/test":
                    self._send_json(HTTPStatus.OK, test_llm_connection(ctx, payload))
                elif path == "/api/skills/fx":
                    self._send_json(HTTPStatus.OK, handle_save_fx(ctx, payload))
                elif path == "/api/assets/libraries":
                    self._send_json(HTTPStatus.OK, save_library_dirs(ctx, payload))
                elif path == "/api/assets/import":
                    self._send_json(HTTPStatus.OK, handle_import_asset(ctx, payload))
                elif path == "/api/assets/upload-voice":
                    self._send_json(HTTPStatus.OK, upload_human_voice(ctx, payload))
                elif path == "/api/assets/upload-bgm":
                    self._send_json(HTTPStatus.OK, upload_custom_bgm(ctx, payload))
                elif path == "/api/assets/preview-voice":
                    self._send_json(HTTPStatus.OK, preview_voice_preset(ctx, payload))
                elif path == "/api/three-vault/import":
                    self._send_json(HTTPStatus.OK, handle_import_three_vault(ctx, payload))
                elif path == "/api/three-vault/delete":
                    self._send_json(HTTPStatus.OK, handle_delete_three_vault(ctx, payload))
                elif path == "/api/skills/fx/import":
                    self._send_json(HTTPStatus.OK, handle_import_fx(ctx, payload))
                elif path == "/api/styles/import":
                    self._send_json(HTTPStatus.OK, handle_import_narrative(ctx, payload))
                elif path == "/api/blueprint":
                    bp = payload.get("blueprint") if "blueprint" in payload else payload
                    self._send_json(HTTPStatus.OK, save_blueprint(ctx, bp, skip_validation=bool(payload.get("skip_validation", False))))
                elif path == "/api/pipeline/rerender-shot":
                    res = rerender_single_shot(ctx, shot_id=str(payload.get("shot_id") or ""), dry_run=bool(payload.get("dry_run", False)))
                    self._send_json(HTTPStatus.ACCEPTED, res)
                elif path == "/api/pipeline/refine-shot":
                    res = refine_single_shot(
                        ctx,
                        shot_id=str(payload.get("shot_id") or ""),
                        instruction=str(payload.get("instruction") or ""),
                        rerender=bool(payload.get("rerender", True)),
                        dry_run=bool(payload.get("dry_run", False)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/chat":
                    result = handle_director_chat(ctx, str(payload.get("message") or ""), dry_run=bool(payload.get("dry_run", False)))
                    if payload.get("stream"):
                        self.send_response(HTTPStatus.OK)
                        self._send_cors_headers()
                        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                        self.send_header("Cache-Control", "no-cache")
                        self.end_headers()
                        text_out = str(result["reply"].get("content") or "")
                        for idx in range(0, len(text_out), 24):
                            self.wfile.write(
                                f"event: delta\ndata: {json.dumps({'text': text_out[idx : idx + 24]}, ensure_ascii=False)}\n\n".encode("utf-8")
                            )
                            self.wfile.flush()
                        self.wfile.write(f"event: done\ndata: {json.dumps(result, ensure_ascii=False)}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    else:
                        self._send_json(HTTPStatus.OK, result)
                elif path == "/api/pipeline/run":
                    res = start_pipeline_async(
                        ctx,
                        action="run",
                        pause_after=payload.get("pause_after") or "stage2_blueprint",
                        dry_run=bool(payload.get("dry_run", False)),
                        reset_before_run=bool(payload.get("reset_before_run", True)),
                        regenerate_blueprint=bool(payload.get("regenerate_blueprint", True)),
                        auto_approve=bool(payload.get("auto_approve", False)),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                elif path == "/api/pipeline/approve":
                    res = start_pipeline_async(
                        ctx,
                        action="approve",
                        pause_after=payload.get("pause_after"),
                        dry_run=bool(payload.get("dry_run", False)),
                        note=str(payload.get("note") or ""),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                elif path == "/api/pipeline/resume":
                    res = start_pipeline_async(
                        ctx,
                        action="resume",
                        pause_after=payload.get("pause_after"),
                        dry_run=bool(payload.get("dry_run", False)),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except (ValueError, FileNotFoundError, StateMachineError, CommandRejectedError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    return StudioHTTPHandler


def create_http_server(
    workflow_root: Path,
    default_workspace: Optional[Path] = None,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> Tuple[ThreadingHTTPServer, StudioAppContext]:
    ctx = StudioAppContext(workflow_root=workflow_root, default_workspace=default_workspace)
    handler_cls = build_http_handler(ctx)
    server = ThreadingHTTPServer((host, port), handler_cls)
    return server, ctx
