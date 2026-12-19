/**
 * 范式 5：潮酷杂志动力学大字（KineticTypeStage2D）
 * 适用于开场破冰、态度宣言、自媒体潮流混剪与高能节奏切镜：
 * - 墨黑 + 荧光酸绿 + 焦糖橙撞色杂志底（含流动跑马灯）
 * - 巨型半透明镂空描边背景字滑行
 * - 左侧高张力动力学拆分大字 + 斜切色条 + 弹跳贴纸标签
 * - 右侧胶片齿孔取景框 + 闪烁 REC 指示灯 + 100% 像素级锐利原图
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BackdropFX2D } from "./BackdropFX2D.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "./types.js";

export const KineticTypeStage2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "打破常规 · 重新定义视觉节奏");
  const subline = String(props.subline || "KINETIC EDITORIAL · NEW WAVE");
  const tags: string[] = Array.isArray(props.tags) && props.tags.length > 0
    ? props.tags.map((x: unknown) => String(x))
    : ["2026 WAVE", "100% CRISP", "NEXT GEN"];
  const urls = extractScreenshotUrls(spec);
  const t = frame / Math.max(1, fps);

  const lines = headline
    .split(/[·\n|\/]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  const displayLines = lines.length > 0 ? lines : [headline];

  const ghostShift = -((frame * 2.4) % 1100);
  const recBlink = Math.floor(frame / Math.max(1, Math.round(fps * 0.45))) % 2 === 0;
  const frameIn = spring({ frame: Math.max(0, frame - 6), fps, config: { damping: 14, stiffness: 120 } });
  const frameRotate = interpolate(frameIn, [0, 1], [6, -1.8]) + Math.sin(t * 1.6) * 0.6;
  const frameScale = interpolate(frameIn, [0, 1], [0.84, 1]);

  const cardW = Math.round(width * 0.45);
  const cardH = Math.round(height * 0.56);

  return (
    <AbsoluteFill style={{ overflow: "hidden", fontFamily: FONT_SANS }}>
      <BackdropFX2D variant="retro_magazine_fx" accent="#BEF264" secondary="#FF5E3A" />

      {/* 巨型半透明镂空描边滑动字 */}
      <div
        style={{
          position: "absolute",
          top: height * 0.2,
          left: ghostShift,
          whiteSpace: "nowrap",
          fontSize: Math.round(height * 0.24),
          fontWeight: 900,
          letterSpacing: 8,
          color: "transparent",
          WebkitTextStroke: "2px rgba(255,255,255,0.09)",
          pointerEvents: "none",
          userSelect: "none",
        }}
      >
        MOTION CRAFT · CREATIVE STUDIO · MOTION CRAFT · CREATIVE STUDIO
      </div>

      {/* 左侧：动力学拆分大字与贴纸标签 */}
      <div
        style={{
          position: "absolute",
          left: width * 0.055,
          top: height * 0.14,
          width: width * 0.43,
          display: "flex",
          flexDirection: "column",
          gap: 18,
          zIndex: 4,
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            alignSelf: "flex-start",
            padding: "6px 14px",
            borderRadius: 6,
            background: "#FF5E3A",
            color: "#FFF",
            fontFamily: FONT_MONO,
            fontSize: 15,
            fontWeight: 800,
            letterSpacing: 2,
            transform: "skewX(-8deg)",
            boxShadow: "5px 5px 0 #BEF264",
          }}
        >
          <span>✦</span>
          <span>{subline}</span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 8 }}>
          {displayLines.map((line, idx) => {
            const p = spring({ frame: Math.max(0, frame - idx * 6), fps, config: { damping: 12, stiffness: 150 } });
            const tx = interpolate(p, [0, 1], [-80, 0]);
            const isAccentLine = idx % 2 === 1;
            return (
              <div
                key={idx}
                style={{
                  transform: `translateX(${tx}px) scale(${interpolate(p, [0, 1], [0.92, 1])})`,
                  opacity: p,
                  alignSelf: "flex-start",
                  padding: isAccentLine ? "8px 20px" : "2px 4px",
                  background: isAccentLine ? "#BEF264" : "transparent",
                  color: isAccentLine ? "#09090D" : "#F8FAFC",
                  fontSize: Math.round(height * (displayLines.length > 2 ? 0.058 : 0.068)),
                  fontWeight: 900,
                  lineHeight: 1.12,
                  letterSpacing: -1,
                  boxShadow: isAccentLine ? "8px 8px 0 #FF5E3A" : "none",
                }}
              >
                {line}
              </div>
            );
          })}
        </div>

        {/* 霓虹贴纸芯片行 */}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 14 }}>
          {tags.slice(0, 3).map((tag, i) => {
            const tp = spring({ frame: Math.max(0, frame - 14 - i * 4), fps, config: { damping: 13, stiffness: 140 } });
            const colors = [
              { bg: "rgba(190,242,100,0.14)", bd: "#BEF264", fg: "#BEF264" },
              { bg: "rgba(255,94,58,0.16)", bd: "#FF5E3A", fg: "#FF9278" },
              { bg: "rgba(56,189,248,0.16)", bd: "#38BDF8", fg: "#7DD3FC" },
            ][i % 3];
            return (
              <div
                key={i}
                style={{
                  padding: "7px 14px",
                  borderRadius: 999,
                  background: colors.bg,
                  border: `1.5px solid ${colors.bd}`,
                  color: colors.fg,
                  fontFamily: FONT_MONO,
                  fontSize: 15,
                  fontWeight: 800,
                  transform: `scale(${tp}) translateY(${Math.sin(t * 2.5 + i) * 3}px)`,
                }}
              >
                # {tag}
              </div>
            );
          })}
        </div>
      </div>

      {/* 右侧：胶片齿孔取景框 + 原图 100% 锐利展示 */}
      <div
        style={{
          position: "absolute",
          right: width * 0.05,
          top: height * 0.13,
          width: cardW,
          height: cardH,
          transform: `scale(${frameScale}) rotate(${frameRotate}deg)`,
          opacity: frameIn,
          background: "#12131A",
          border: "4px solid #BEF264",
          borderRadius: 14,
          boxShadow: "14px 14px 0 #FF5E3A, 0 28px 60px rgba(0,0,0,0.65)",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          zIndex: 5,
        }}
      >
        {/* 胶片顶部齿孔与 REC 状态栏 */}
        <div
          style={{
            height: 36,
            background: "#0A0B0F",
            borderBottom: "2px solid rgba(190,242,100,0.4)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "0 14px",
            fontFamily: FONT_MONO,
            fontSize: 13,
            color: "#E2E8F0",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span
              style={{
                width: 10,
                height: 10,
                borderRadius: "50%",
                background: recBlink ? "#EF4444" : "#7F1D1D",
                boxShadow: recBlink ? "0 0 10px #EF4444" : "none",
              }}
            />
            <span style={{ fontWeight: 800, color: "#BEF264" }}>REC · 24FPS</span>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            {Array.from({ length: 6 }).map((_, k) => (
              <span key={k} style={{ width: 12, height: 8, borderRadius: 2, background: "rgba(255,255,255,0.2)" }} />
            ))}
          </div>
          <span style={{ color: "#94A3B8" }}>00:0{Math.floor(t)}:{String(Math.floor((t % 1) * 24)).padStart(2, "0")}</span>
        </div>

        {/* 原图本体：零模糊、零遮罩 */}
        <div style={{ flex: 1, position: "relative", background: "#090B12", overflow: "hidden" }}>
          {urls[0] ? (
            <img
              src={urls[0]}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                imageRendering: "auto",
              }}
            />
          ) : null}
        </div>

        {/* 底部胶片齿孔条 */}
        <div
          style={{
            height: 24,
            background: "#0A0B0F",
            borderTop: "2px solid rgba(255,94,58,0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-around",
            padding: "0 12px",
          }}
        >
          {Array.from({ length: 12 }).map((_, k) => (
            <span key={k} style={{ width: 16, height: 8, borderRadius: 2, background: "rgba(255,255,255,0.16)" }} />
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};
