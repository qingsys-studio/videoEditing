"""L2 创意代码沙盒安全审核器：静态阻断网络/存储/eval/越权 DOM 与非确定性 API，违规自动回退安全 DSL。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple
import re


SANDBOX_FORBIDDEN_RULES: Tuple[Tuple[str, re.Pattern[str], str], ...] = (
    ("NETWORK_FETCH", re.compile(r"\b(fetch|XMLHttpRequest|WebSocket|EventSource|navigator\.sendBeacon)\b"), "禁止沙盒脚本发起任何网络请求"),
    ("STORAGE_ACCESS", re.compile(r"\b(localStorage|sessionStorage|indexedDB|document\.cookie)\b"), "禁止沙盒脚本访问浏览器持久化存储或 Cookie"),
    ("DYNAMIC_EXEC", re.compile(r"\b(eval|Function)\s*\(|new\s+Function\b"), "禁止使用 eval 或动态 Function 构造"),
    ("HOST_ESCAPE", re.compile(r"\b(window\.parent|window\.top|chrome\.webview|globalThis\.process|require\s*\()"), "禁止越权访问宿主桥接或父级窗口"),
    ("NON_DETERMINISTIC", re.compile(r"\b(Date\.now|performance\.now|Math\.random|requestAnimationFrame|setInterval|setTimeout)\b"), "禁止使用破坏确定性的墙钟/裸随机/非托管定时器"),
)

MAX_SANDBOX_SCRIPT_CHARS = 32000
DEFAULT_SANDBOX_FRAME_TIMEOUT_MS = 5000


@dataclass
class SandboxAuditResult:
    """精雕创意代码安全审计结果。"""

    safe: bool
    violations: List[str] = field(default_factory=list)
    fallback_stage: str = "ROIRevealStage2D"
    frame_timeout_ms: int = DEFAULT_SANDBOX_FRAME_TIMEOUT_MS

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def audit_sandbox_script(
    code: str,
    *,
    fallback_stage: str = "ROIRevealStage2D",
    frame_timeout_ms: int = DEFAULT_SANDBOX_FRAME_TIMEOUT_MS,
) -> SandboxAuditResult:
    """对 AI 生成的创意舞台代码执行静态安全审计（Fail Closed）。"""
    violations: List[str] = []
    text = str(code or "")
    if not text.strip():
        violations.append("EMPTY_SCRIPT: 创意脚本为空")
    if len(text) > MAX_SANDBOX_SCRIPT_CHARS:
        violations.append(f"SCRIPT_TOO_LARGE: 脚本长度 {len(text)} 超出上限 {MAX_SANDBOX_SCRIPT_CHARS}")

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("//"):
            continue
        for rule_id, pat, reason in SANDBOX_FORBIDDEN_RULES:
            m = pat.search(line)
            if m:
                violations.append(f"{rule_id} (L{lineno}): 命中禁用符号 `{m.group(0)}` — {reason}")

    return SandboxAuditResult(
        safe=(len(violations) == 0),
        violations=violations,
        fallback_stage=fallback_stage,
        frame_timeout_ms=max(500, int(frame_timeout_ms)),
    )
