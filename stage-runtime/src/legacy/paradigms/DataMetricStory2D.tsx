/**
 * 范式 6：动态数据与 3D 等轴积木推演（DataMetricStory2D）
 * 适用于数据拆解、效率对比、知识科普与增长叙事：
 * - 深紫电光等高线动态背景
 * - 实时滚数大指标（+340%）+ 弹簧生长柱状图 + 3D 等轴测立体积木堆栈动画
 * - 右侧高清素材视窗 + 动态手绘风虚线引导箭头直指数据高点
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BackdropFX2D } from "./BackdropFX2D.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "./types.js";

/** 绘制单个纯 SVG 3D 等轴测积木块（三面真实明暗配色） */
const IsoCube: React.FC<{
  cx: number;
  cy: number;
  size: number;
  topColor: string;
  leftColor: string;
  rightColor: string;
  opacity?: number;
}> = ({ cx, cy, size, topColor, leftColor, rightColor, opacity = 1 }) => {
  const dx = size * 0.866;
  const dy = size * 0.5;
  const topPts = `${cx},${cy - size} ${cx + dx},${cy - dy} ${cx},${cy} ${cx - dx},${cy - dy}`;
  const leftPts = `${cx - dx},${cy - dy} ${cx},${cy} ${cx},${cy + size} ${cx - dx},${cy + dy}`;
  const rightPts = `${cx + dx},${cy - dy} ${cx},${cy} ${cx},${cy + size} ${cx + dx},${cy + dy}`;
  return (
    <g opacity={opacity}>
      <polygon points={topPts} fill={topColor} stroke="rgba(255,255,255,0.35)" strokeWidth={1.2} />
      <polygon points={leftPts} fill={leftColor} stroke="rgba(15,23,42,0.25)" strokeWidth={1.2} />
      <polygon points={rightPts} fill={rightColor} stroke="rgba(15,23,42,0.25)" strokeWidth={1.2} />
    </g>
  );
};

export const DataMetricStory2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "效率飙升 · 动态数据可视化");
  const metricValue = Number(props.metric_value || 340);
  const metricSuffix = String(props.metric_suffix || "%");
  const metricLabel = String(props.metric_label || "创作节奏与画面信息密度提升");
  const urls = extractScreenshotUrls(spec);
  const t = frame / Math.max(1, fps);

  const countProgress = spring({ frame, fps, config: { damping: 20, stiffness: 65 } });
  const displayNum = Math.round(metricValue * countProgress);

  const bars = [
    { label: "W1", pct: 0.34, color: "#6366F1" },
    { label: "W2", pct: 0.52, color: "#8B5CF6" },
    { label: "W3", pct: 0.68, color: "#EC4899" },
    { label: "W4", pct: 0.85, color: "#22D3EE" },
    { label: "NOW", pct: 1.0, color: "#BEF264" },
  ];

  const cardIn = spring({ frame: Math.max(0, frame - 8), fps, config: { damping: 15, stiffness: 110 } });
  const arrowDraw = interpolate(frame, [16, 42], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ overflow: "hidden", fontFamily: FONT_SANS }}>
      <BackdropFX2D variant="kinetic_data_fx" accent="#22D3EE" secondary="#A855F7" />

      {/* 顶部标题 */}
      <div style={{ position: "absolute", left: width * 0.05, top: height * 0.055, right: width * 0.05, display: "flex", justifyContent: "space-between", alignItems: "center", zIndex: 4 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{ width: 10, height: 42, borderRadius: 5, background: "linear-gradient(180deg, #22D3EE, #A855F7)" }} />
          <div>
            <div style={{ fontSize: 13, fontFamily: FONT_MONO, color: "#22D3EE", letterSpacing: 2.5, fontWeight: 700 }}>
              DATA STORY · ISOMETRIC BLOCKS
            </div>
            <div style={{ fontSize: Math.round(height * 0.042), fontWeight: 900, color: "#F8FAFC" }}>{headline}</div>
          </div>
        </div>
        <div
          style={{
            padding: "8px 16px",
            borderRadius: 999,
            background: "rgba(34,211,238,0.14)",
            border: "1px solid rgba(34,211,238,0.45)",
            color: "#67E8F9",
            fontFamily: FONT_MONO,
            fontSize: 14,
            fontWeight: 700,
          }}
        >
          LIVE TELEMETRY
        </div>
      </div>

      {/* 左侧数据仪表盘 + 动态柱状图 + 等轴3D积木堆 */}
      <div
        style={{
          position: "absolute",
          left: width * 0.05,
          top: height * 0.17,
          width: width * 0.44,
          height: height * 0.61,
          borderRadius: 22,
          background: "rgba(15,23,42,0.72)",
          border: "1.5px solid rgba(167,139,250,0.35)",
          boxShadow: "0 24px 60px rgba(0,0,0,0.45)",
          padding: "26px 30px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          zIndex: 4,
        }}
      >
        {/* 顶部核心大数字 + 右上角 3D 等轴积木堆栈 */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
          <div>
            <div style={{ fontSize: 15, color: "#94A3B8", fontWeight: 600 }}>{metricLabel}</div>
            <div
              style={{
                fontSize: Math.round(height * 0.105),
                fontWeight: 900,
                fontFamily: FONT_MONO,
                lineHeight: 1.02,
                marginTop: 6,
                background: "linear-gradient(90deg, #BEF264 0%, #22D3EE 55%, #C084FC 100%)",
                WebkitBackgroundClip: "text",
                color: "transparent",
              }}
            >
              +{displayNum}
              {metricSuffix}
            </div>
          </div>

          {/* 3D 等轴测积木动态堆叠（纯 SVG 锐利渲染） */}
          <svg width={180} height={150} viewBox="0 0 180 150">
            {[
              { cx: 90, cy: 112, top: "#38BDF8", left: "#0284C7", right: "#0369A1", delay: 2 },
              { cx: 56, cy: 94, top: "#C084FC", left: "#9333EA", right: "#6B21A8", delay: 6 },
              { cx: 124, cy: 94, top: "#FB7185", left: "#E11D48", right: "#9F1239", delay: 10 },
              { cx: 90, cy: 76, top: "#BEF264", left: "#84CC16", right: "#4D7C0F", delay: 15 },
              { cx: 90, cy: 40, top: "#FDE047", left: "#EAB308", right: "#A16207", delay: 21 },
            ].map((b, idx) => {
              const bp = spring({ frame: Math.max(0, frame - b.delay), fps, config: { damping: 12, stiffness: 140 } });
              const dropY = interpolate(bp, [0, 1], [-45, 0]) + Math.sin(t * 2.4 + idx) * 2.5;
              return (
                <IsoCube
                  key={idx}
                  cx={b.cx}
                  cy={b.cy + dropY}
                  size={20}
                  topColor={b.top}
                  leftColor={b.left}
                  rightColor={b.right}
                  opacity={bp}
                />
              );
            })}
          </svg>
        </div>

        {/* 动态柱状图区域 */}
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", height: height * 0.28, gap: 18, paddingTop: 18, borderTop: "1px solid rgba(255,255,255,0.09)" }}>
          {bars.map((bar, i) => {
            const p = spring({ frame: Math.max(0, frame - 6 - i * 4), fps, config: { damping: 13, stiffness: 110 } });
            const barH = Math.round(height * 0.22 * bar.pct * p);
            return (
              <div key={bar.label} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
                <div style={{ fontFamily: FONT_MONO, fontSize: 14, fontWeight: 800, color: bar.color, opacity: p }}>
                  {Math.round(bar.pct * 100)}%
                </div>
                <div
                  style={{
                    width: "100%",
                    height: Math.max(8, barH),
                    borderRadius: "10px 10px 4px 4px",
                    background: `linear-gradient(180deg, ${bar.color} 0%, rgba(15,23,42,0.6) 100%)`,
                    boxShadow: `0 0 20px ${bar.color}55`,
                    borderTop: `3px solid #FFF`,
                  }}
                />
                <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#CBD5E1", fontWeight: 700 }}>{bar.label}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 右侧高清素材卡片 */}
      <div
        style={{
          position: "absolute",
          right: width * 0.05,
          top: height * 0.2,
          width: width * 0.42,
          height: height * 0.54,
          borderRadius: 20,
          background: "#0B1120",
          border: "2.5px solid #22D3EE",
          boxShadow: "0 24px 64px rgba(0,0,0,0.55), 0 0 0 6px rgba(34,211,238,0.14)",
          overflow: "hidden",
          transform: `translateY(${interpolate(cardIn, [0, 1], [36, 0])}px) scale(${interpolate(cardIn, [0, 1], [0.92, 1])})`,
          opacity: cardIn,
          zIndex: 4,
        }}
      >
        {urls[0] ? (
          <img src={urls[0]} style={{ width: "100%", height: "100%", objectFit: "cover", imageRendering: "auto" }} />
        ) : null}
      </div>

      {/* 手绘风动态虚线引导箭头：从数据峰值指向右侧素材 */}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 6 }}>
        <defs>
          <marker id="hand-arrow" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto">
            <path d="M 1 1 L 11 6 L 1 11 Z" fill="#BEF264" />
          </marker>
        </defs>
        <path
          d={`M ${width * 0.44} ${height * 0.56} C ${width * 0.49} ${height * 0.44}, ${width * 0.5} ${height * 0.34}, ${width * 0.535} ${height * 0.37}`}
          fill="none"
          stroke="#BEF264"
          strokeWidth={4}
          strokeDasharray="10 7"
          pathLength={1}
          strokeDashoffset={1 - arrowDraw}
          markerEnd={arrowDraw > 0.85 ? "url(#hand-arrow)" : undefined}
        />
      </svg>
    </AbsoluteFill>
  );
};
