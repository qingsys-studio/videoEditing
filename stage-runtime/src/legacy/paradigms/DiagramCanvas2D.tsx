/**
 * 范式 A：逻辑图解 / 无限白板画布（diagram_canvas · 高饱满度升级版）。
 * 大幅提升节点卡片视觉占比，接入 BackdropFX2D 动态背景，增加双层发光连线、多光珠流与步骤指示条。
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BackdropFX2D } from "./BackdropFX2D.js";
import { FONT_MONO, FONT_SANS, extractScreenshotUrls, type DiagramEdge, type DiagramNode, type ParadigmSceneProps } from "./types.js";

function buildDefaultNodes(headline: string, subtext: string, imgs: string[]): DiagramNode[] {
  return [
    { id: "N1", badge: "01 INPUT", label: "核心痛点 / 输入", detail: subtext || "原始信息与复杂素材", x: 0.19, y: 0.48 },
    { id: "N2", badge: "02 ENGINE", label: headline || "核心处理引擎", detail: "结构化拆解与智能编排", x: 0.50, y: 0.40, highlight: true, image_url: imgs[0] },
    { id: "N3", badge: "03 OUTPUT", label: "清晰成果输出", detail: "高信息密度视觉呈现", x: 0.81, y: 0.50, image_url: imgs[1] },
  ];
}

export const DiagramCanvas2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const imgs = extractScreenshotUrls(spec);
  const headline = String(props.headline || props.title || "逻辑结构推演");
  const subtext = String(props.subtext || spec.motion_spec?.visual_metaphor || "");
  const boardTheme = String(props.board_theme || "paper_formula").toLowerCase();
  const isDark = boardTheme === "blueprint_dark";

  const rawNodes = Array.isArray(props.nodes) && props.nodes.length > 0 ? (props.nodes as DiagramNode[]) : buildDefaultNodes(headline, subtext, imgs);
  const nodes: Array<DiagramNode & { cx: number; cy: number }> = rawNodes.map((n, i) => {
    const count = rawNodes.length;
    const defX = count === 1 ? 0.5 : 0.19 + (0.62 * i) / Math.max(1, count - 1);
    const defY = 0.45 + (i % 2 === 0 ? 0.04 : -0.05);
    let validImg: string | undefined;
    if (n.image_url && /^(https?:|data:)/i.test(n.image_url)) {
      validImg = n.image_url;
    } else if (n.image_url && imgs.length > 0) {
      const base = String(n.image_url).split(/[\\/]/).pop()?.toLowerCase() || "";
      validImg = imgs.find((u) => decodeURIComponent(u).toLowerCase().includes(base)) || imgs[i % imgs.length];
    } else if (!n.image_url && ((i === 1 && imgs[0]) || (i === 2 && imgs[1]))) {
      validImg = i === 1 ? imgs[0] : imgs[1];
    }
    return {
      ...n,
      cx: Math.round((typeof n.x === "number" ? n.x : defX) * width),
      cy: Math.round((typeof n.y === "number" ? n.y : defY) * height),
      image_url: validImg && /^(https?:|data:)/i.test(validImg) ? validImg : undefined,
    };
  });

  const rawEdges: DiagramEdge[] =
    Array.isArray(props.edges) && props.edges.length > 0
      ? (props.edges as DiagramEdge[])
      : nodes.slice(0, -1).map((n, i) => ({ from: n.id, to: nodes[i + 1].id, label: i === 0 ? "驱动" : "输出" }));

  const nodeMap = new Map(nodes.map((n) => [n.id, n]));
  const accent = String(props.accent_color || spec.fx_preset?.palette?.accent || (isDark ? "#38BDF8" : "#2563EB"));
  const textColor = isDark ? "#F1F5F9" : "#0F172A";
  const mutedColor = isDark ? "#94A3B8" : "#475569";

  const progress = frame / Math.max(1, durationInFrames - 1);
  const focusIdx = Math.min(nodes.length - 1, Math.floor(progress * nodes.length * 1.15));
  const inOverview = progress > 0.78;
  const targetNode = nodes[focusIdx] || nodes[0];
  const camZoom = inOverview
    ? interpolate(progress, [0.78, 0.95], [1.08, 1.0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : interpolate(progress, [0, 0.15], [1.0, 1.08], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const panX = inOverview ? 0 : (width * 0.5 - targetNode.cx) * 0.2;
  const panY = inOverview ? 0 : (height * 0.45 - targetNode.cy) * 0.15;

  const safeBottom = spec.reserve_subtitle_zone ? Math.round(height * 0.2) : Math.round(height * 0.08);
  // 加大节点卡片尺寸，让主体占满有效视觉区
  const cardW = Math.round(Math.min(width * 0.29, 460));

  return (
    <AbsoluteFill style={{ fontFamily: FONT_SANS, overflow: "hidden" }}>
      <BackdropFX2D variant={isDark ? "blueprint_grid_fx" : "editorial_paper_fx"} accent={accent} secondary="#6366F1" />

      {/* 顶部标头 + 步骤进度胶囊 */}
      <div style={{ position: "absolute", top: 30, left: 46, right: 46, zIndex: 10, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <div style={{ fontSize: 12, fontFamily: FONT_MONO, color: accent, letterSpacing: 2, fontWeight: 800 }}>
            DIAGRAM · VISUAL LOGIC
          </div>
          <div style={{ fontSize: Math.round(Math.min(width, height) * 0.042), fontWeight: 900, color: textColor, marginTop: 2 }}>
            {headline}
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {nodes.map((n, i) => {
            const active = inOverview || i <= focusIdx;
            return (
              <div
                key={n.id}
                style={{
                  padding: "5px 12px",
                  borderRadius: 999,
                  fontSize: 12,
                  fontFamily: FONT_MONO,
                  fontWeight: 800,
                  backgroundColor: active ? accent : isDark ? "rgba(30,41,59,0.7)" : "rgba(15,23,42,0.08)",
                  color: active ? "#FFFFFF" : mutedColor,
                }}
              >
                0{i + 1}
              </div>
            );
          })}
        </div>
      </div>

      {/* 无限画布舞台 */}
      <div style={{ position: "absolute", inset: 0, paddingBottom: safeBottom, transform: `translate(${panX}px, ${panY}px) scale(${camZoom})`, transformOrigin: "center center" }}>
        {/* 双层发光贝塞尔连线 + 多光珠能量流 */}
        <svg width={width} height={height} style={{ position: "absolute", inset: 0, overflow: "visible" }}>
          <defs>
            <marker id="diag-arrow-v2" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill={accent} />
            </marker>
          </defs>
          {rawEdges.map((edge, idx) => {
            const a = nodeMap.get(edge.from);
            const b = nodeMap.get(edge.to);
            if (!a || !b) return null;
            const edgeStart = Math.round((idx + 0.4) * (fps * 0.35));
            const drawProg = interpolate(frame, [edgeStart, edgeStart + Math.round(fps * 0.5)], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
            const mx = (a.cx + b.cx) / 2;
            const my = (a.cy + b.cy) / 2 - 58;
            const pathD = `M ${a.cx} ${a.cy} Q ${mx} ${my} ${b.cx} ${b.cy}`;
            const approxLen = Math.hypot(b.cx - a.cx, b.cy - a.cy) * 1.3;

            return (
              <g key={`${edge.from}-${edge.to}-${idx}`}>
                {/* 外层柔光轨 */}
                <path d={pathD} fill="none" stroke={accent} strokeOpacity={0.22} strokeWidth={11} strokeDasharray={approxLen} strokeDashoffset={approxLen * (1 - drawProg)} />
                {/* 核心锐利轨 */}
                <path d={pathD} fill="none" stroke={accent} strokeWidth={3.5} strokeDasharray={approxLen} strokeDashoffset={approxLen * (1 - drawProg)} markerEnd={drawProg > 0.85 ? "url(#diag-arrow-v2)" : undefined} />
                {drawProg >= 1 &&
                  [0, 0.33, 0.66].map((phase) => {
                    const pt = (((frame - edgeStart) / Math.max(20, fps)) + phase) % 1;
                    const px = (1 - pt) * (1 - pt) * a.cx + 2 * (1 - pt) * pt * mx + pt * pt * b.cx;
                    const py = (1 - pt) * (1 - pt) * a.cy + 2 * (1 - pt) * pt * my + pt * pt * b.cy;
                    return <circle key={phase} cx={px} cy={py} r={6} fill={accent} />;
                  })}
                {edge.label && drawProg > 0.55 && (
                  <g transform={`translate(${mx}, ${my - 10})`}>
                    <rect x={-46} y={-15} width={92} height={28} rx={14} fill={isDark ? "#0F172A" : "#FFFFFF"} stroke={accent} strokeWidth={1.8} />
                    <text textAnchor="middle" y={4} fontSize={13} fontWeight={800} fill={accent}>
                      {edge.label}
                    </text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>

        {/* 高饱满度 2D 节点卡片 */}
        {nodes.map((node, idx) => {
          const appear = spring({ frame: Math.max(0, frame - idx * 6), fps, config: { damping: 15, stiffness: 125 } });
          const isFocused = !inOverview && idx === focusIdx;
          return (
            <div
              key={node.id}
              style={{
                position: "absolute",
                left: node.cx - cardW / 2,
                top: node.cy - (node.image_url ? 145 : 92),
                width: cardW,
                background: isDark ? "rgba(15, 23, 42, 0.94)" : "rgba(255, 255, 255, 0.96)",
                border: `${isFocused || node.highlight ? 3 : 1.5}px solid ${isFocused || node.highlight ? accent : isDark ? "rgba(148,163,184,0.28)" : "rgba(15,23,42,0.14)"}`,
                borderRadius: 18,
                padding: "18px 20px",
                boxShadow: isFocused
                  ? `0 26px 60px ${isDark ? "rgba(56,189,248,0.28)" : "rgba(37,99,235,0.24)"}, 0 0 0 6px ${isDark ? "rgba(56,189,248,0.14)" : "rgba(37,99,235,0.1)"}`
                  : "0 14px 32px rgba(15,23,42,0.12)",
                transform: `scale(${(0.86 + appear * 0.14) * (isFocused ? 1.05 : 0.97)}) translateY(${(1 - appear) * 20}px)`,
                opacity: appear * (inOverview || isFocused ? 1 : 0.72),
                zIndex: isFocused ? 8 : 3,
              }}
            >
              {node.badge && (
                <div style={{ display: "inline-block", padding: "2px 8px", borderRadius: 6, backgroundColor: isDark ? "rgba(56,189,248,0.16)" : "rgba(37,99,235,0.1)", fontSize: 12, fontFamily: FONT_MONO, fontWeight: 800, color: accent, marginBottom: 6 }}>
                  {node.badge}
                </div>
              )}
              <div style={{ fontSize: 24, fontWeight: 900, color: textColor, lineHeight: 1.25 }}>{node.label}</div>
              {node.detail && <div style={{ fontSize: 15, color: mutedColor, marginTop: 6, lineHeight: 1.45 }}>{node.detail}</div>}
              {node.image_url && (
                <img
                  src={node.image_url}
                  style={{
                    width: "100%",
                    height: 175,
                    objectFit: "cover",
                    borderRadius: 10,
                    marginTop: 12,
                    border: `1.5px solid ${isDark ? "rgba(148,163,184,0.24)" : "rgba(15,23,42,0.12)"}`,
                  }}
                />
              )}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
