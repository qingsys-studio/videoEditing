/**
 * 轻量安全 Markdown 渲染器（零外部依赖，强制 HTML 转义防 XSS）。
 * 支持：代码块、行内代码、标题、加粗、斜体、有序/无序列表与段落间距。
 */

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderInline(escaped: string): string {
  const codeTokens: string[] = [];
  let text = escaped.replace(/`([^`\n]+)`/g, (_m, code: string) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code class="md-inline-code">${code}</code>`);
    return `@@CODE_${idx}@@`;
  });

  text = text.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/\*([^*\n]+?)\*/g, "<em>$1</em>");

  return text.replace(/@@CODE_(\d+)@@/g, (_m, idxStr: string) => codeTokens[Number(idxStr)] || "");
}

export function renderSafeMarkdown(markdown: string): string {
  const src = (markdown || "").replace(/\r\n/g, "\n");
  if (!src.trim()) return "";

  const fencedBlocks: string[] = [];
  const withPlaceholders = src.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_m, lang: string, body: string) => {
    const idx = fencedBlocks.length;
    const langTag = lang ? `<div class="md-code-lang">${escapeHtml(lang)}</div>` : "";
    fencedBlocks.push(`<div class="md-code-wrap">${langTag}<pre class="md-code-block"><code>${escapeHtml(body.replace(/\n$/, ""))}</code></pre></div>`);
    return `\n@@FENCE_${idx}@@\n`;
  });

  const lines = withPlaceholders.split("\n");
  const out: string[] = [];
  let listMode: "ul" | "ol" | null = null;
  let paraBuf: string[] = [];

  const flushPara = () => {
    if (!paraBuf.length) return;
    out.push(`<p class="md-p">${paraBuf.join("<br />")}</p>`);
    paraBuf = [];
  };

  const closeList = () => {
    if (!listMode) return;
    out.push(`</${listMode}>`);
    listMode = null;
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    const fenceMatch = line.trim().match(/^@@FENCE_(\d+)@@$/);
    if (fenceMatch) {
      flushPara();
      closeList();
      out.push(fencedBlocks[Number(fenceMatch[1])] || "");
      continue;
    }

    if (!line.trim()) {
      flushPara();
      closeList();
      continue;
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushPara();
      closeList();
      const level = Math.min(4, headingMatch[1].length);
      out.push(`<h${level} class="md-h md-h${level}">${renderInline(escapeHtml(headingMatch[2].trim()))}</h${level}>`);
      continue;
    }

    const ulMatch = line.match(/^\s*[-*•]\s+(.+)$/);
    if (ulMatch) {
      flushPara();
      if (listMode !== "ul") {
        closeList();
        listMode = "ul";
        out.push('<ul class="md-list">');
      }
      out.push(`<li>${renderInline(escapeHtml(ulMatch[1]))}</li>`);
      continue;
    }

    const olMatch = line.match(/^\s*\d+\.\s+(.+)$/);
    if (olMatch) {
      flushPara();
      if (listMode !== "ol") {
        closeList();
        listMode = "ol";
        out.push('<ol class="md-list">');
      }
      out.push(`<li>${renderInline(escapeHtml(olMatch[1]))}</li>`);
      continue;
    }

    closeList();
    paraBuf.push(renderInline(escapeHtml(line)));
  }

  flushPara();
  closeList();
  return out.join("");
}
