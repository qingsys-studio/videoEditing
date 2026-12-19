import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "../../bridge/remotion-shim";

export interface DiagramNodeSpec {
  id: string;
  title: string;
  badge?: string;
  formula?: string;
  x: number;
  y: number;
  w?: number;
  h?: number;
  accent?: string;
}

export interface DiagramEdgeSpec {
  from: string;
  to: string;
  label?: string;
}

export interface InfiniteDiagramCanvasProps {
  title?: string;
  background?: string;
  nodes: DiagramNodeSpec[];
  edges: DiagramEdgeSpec[];
  cutStartSec: number;
  cutEndSec: number;
}

/**
 * 无限 2D 矢量逻辑图解与公式画布：
 * - 支持节点卡片 + 数学/代码公式块 + 有向贝塞尔连线生长 + 流动数据光点；
 * - 虚拟摄影机按时间在无限画布上平滑平移与聚焦当前活跃节点，告别 PPT 翻页割裂感。
 */
export const InfiniteDiagramCanvas2D: React.FC<InfiniteDiagramCanvasProps> = ({
  title = "结构化逻辑与架构推演",
  background = "#090d16",
  nodes,
  edges,
  cutStartSec,
  cutEndSec,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const timeSec = frame / Math.max(1, fps);
  const span = Math.max(0.2, cutEndSec - cutStartSec);
  const progress = Math.min(1, Math.max(0, (timeSec - cutStartSec) / span));

  const safeNodes = nodes.length > 0 ? nodes : [
    { id: "n1", title: "输入素材与背景", badge: "STEP 1", formula: "Vault/media (Read-Only)", x: 240, y: 420, accent: "#38bdf8" },
    { id: "n2", title: "WorldSpec v2.1 场景图", badge: "STEP 2", formula: "scenes[] + cuts[] + overlays[]", x: 820, y: 360, accent: "#818cf8" },
    { id: "n3", title: "确定性离屏直出", badge: "STEP 3", formula: "F(WorldSpec, t) -> BT.709 MP4", x: 1400, y: 440, accent: "#34d399" },
  ];
  const safeEdges = edges.length > 0 ? edges : [
    { from: "n1", to: "n2", label: "SHA256 索引" },
    { from: "n2", to: "n3", label: "renderAt(t)" },
  ];

  const nodeMap = new Map(safeNodes.map((n) => [n.id, n]));
  const activeIdx = Math.min(safeNodes.length - 1, Math.floor(progress * safeNodes.length));
  const targetNode = safeNodes[activeIdx];

  // 平滑虚拟摄影机：轻微推进并跟随当前活跃节点，确保全屏清晰不裁切
  const focusX = interpolate(progress, [0, 1], [safeNodes[0].x, safeNodes[safeNodes.length - 1].x]);
  const focusY = interpolate(progress, [0, 1], [safeNodes[0].y, safeNodes[safeNodes.length - 1].y]);
  const camZoom = interpolate(progress, [0, 0.2, 0.85, 1], [0.96, 1.08, 1.08, 0.98]);
  const tx = width * 0.5 - focusX * camZoom;
  const ty = height * 0.52 - focusY * camZoom;

  return (
    <AbsoluteFill style={{ background, overflow: "hidden" }}>
      {/* 无限矢量工程点阵背景 */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: "radial-gradient(rgba(148, 163, 184, 0.22) 1.5px, transparent 1.5px)",
          backgroundSize: "36px 36px",
          backgroundPosition: `${tx * 0.35}px ${ty * 0.35}px`,
        }}
      />

      {/* 顶栏标题 */}
      <div
        style={{
          position: "absolute",
          top: 36,
          left: 56,
          zIndex: 20,
          color: "#f8fafc",
          fontSize: 28,
          fontWeight: 800,
          letterSpacing: 1,
        }}
      >
        {title}
      </div>

      {/* 无限画布世界层 */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: 2400,
          height: 1400,
          transformOrigin: "top left",
          transform: `translate(${tx}px, ${ty}px) scale(${camZoom})`,
        }}
      >
        <svg width="2400" height="1400" style={{ position: "absolute", inset: 0, overflow: "visible" }}>
          {safeEdges.map((edge, idx) => {
            const a = nodeMap.get(edge.from);
            const b = nodeMap.get(edge.to);
            if (!a || !b) return null;
            const aw = a.w ?? 360;
            const ah = a.h ?? 156;
            const bh = b.h ?? 156;
            const x1 = a.x + aw * 0.5;
            const y1 = a.y;
            const x2 = b.x - (b.w ?? 360) * 0.5;
            const y2 = b.y;
            const mx = (x1 + x2) * 0.5;
            const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
            const edgeProg = Math.min(1, Math.max(0, progress * safeEdges.length - idx * 0.45));
            const pulseT = (progress * 2.2 + idx * 0.3) % 1;
            const px = x1 + (x2 - x1) * pulseT;
            const py = y1 + (y2 - y1) * pulseT;
            return (
              <g key={`${edge.from}-${edge.to}-${idx}`}>
                <path d={d} fill="none" stroke="rgba(56, 189, 248, 0.25)" strokeWidth="4" />
                <path
                  d={d}
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth="4.5"
                  strokeDasharray="1000"
                  strokeDashoffset={1000 * (1 - edgeProg)}
                  strokeLinecap="round"
                />
                {edgeProg > 0.2 && <circle cx={px} cy={py} r="7" fill="#34d399" />}
                {edge.label && (
                  <text
                    x={mx}
                    y={(y1 + y2) * 0.5 - 28}
                    fill="#cbd5e1"
                    fontSize="18"
                    fontWeight="600"
                    textAnchor="middle"
                  >
                    {edge.label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>

        {safeNodes.map((node) => {
          const nw = node.w ?? 360;
          const nh = node.h ?? 156;
          const isActive = node.id === targetNode.id;
          const accent = node.accent || "#38bdf8";
          return (
            <div
              key={node.id}
              style={{
                position: "absolute",
                left: node.x - nw * 0.5,
                top: node.y - nh * 0.5,
                width: nw,
                minHeight: nh,
                background: isActive ? "rgba(15, 23, 42, 0.94)" : "rgba(15, 23, 42, 0.72)",
                border: `2px solid ${isActive ? accent : "rgba(148, 163, 184, 0.28)"}`,
                borderRadius: 18,
                padding: "18px 22px",
                boxSizing: "border-box",
                boxShadow: isActive ? `0 0 36px ${accent}44` : "0 10px 28px rgba(0,0,0,0.35)",
                color: "#f8fafc",
              }}
            >
              {node.badge && (
                <div style={{ fontSize: 13, fontWeight: 700, color: accent, letterSpacing: 1.5 }}>
                  {node.badge}
                </div>
              )}
              <div style={{ fontSize: 24, fontWeight: 800, marginTop: 4 }}>{node.title}</div>
              {node.formula && (
                <div
                  style={{
                    marginTop: 10,
                    padding: "8px 12px",
                    borderRadius: 8,
                    background: "rgba(2, 6, 23, 0.78)",
                    border: "1px solid rgba(148, 163, 184, 0.22)",
                    fontFamily: "Consolas, 'Cascadia Code', monospace",
                    fontSize: 15,
                    color: "#e2e8f0",
                  }}
                >
                  {node.formula}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
