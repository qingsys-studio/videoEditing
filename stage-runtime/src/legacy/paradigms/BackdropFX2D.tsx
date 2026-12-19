/**
 * 模块化 2D 动态背景特效层（BackdropFX2D）：
 * 为所有 2D 锐利范式提供高饱满度动态氛围光效、浮动几何粒子、跑马灯、波形等高线与漫画星芒，
 * 严格位于底层，绝不污染前景原图清晰度。
 */

import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_MONO, FONT_SANS } from "./types.js";

export type BackdropVariant =
  | "editorial_paper_fx"
  | "blueprint_grid_fx"
  | "studio_dark_fx"
  | "comic_burst_fx"
  | "retro_magazine_fx"
  | "kinetic_data_fx"
  | "cyber_comic_fx";

export const BackdropFX2D: React.FC<{
  variant: BackdropVariant;
  accent?: string;
  secondary?: string;
}> = ({ variant, accent = "#38BDF8", secondary = "#818CF8" }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const t = frame / Math.max(1, fps);

  if (variant === "editorial_paper_fx") {
    const orb1X = width * (0.16 + Math.sin(t * 0.7) * 0.07);
    const orb1Y = height * (0.22 + Math.cos(t * 0.6) * 0.06);
    const orb2X = width * (0.84 + Math.cos(t * 0.55) * 0.06);
    const orb2Y = height * (0.74 + Math.sin(t * 0.65) * 0.06);
    const waveShift = (t * 42) % 240;
    return (
      <AbsoluteFill
        style={{
          background: "linear-gradient(135deg, #F6EFE4 0%, #EDE7DC 52%, #E4EAF4 100%)",
          overflow: "hidden",
          pointerEvents: "none",
        }}
      >
        {/* 丰富暖色/冷色大块有机色斑，告别空洞纯白 */}
        <div
          style={{
            position: "absolute",
            left: orb1X - 420,
            top: orb1Y - 420,
            width: 840,
            height: 840,
            borderRadius: "50%",
            background: "radial-gradient(circle, rgba(251,146,60,0.28) 0%, rgba(251,146,60,0) 66%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: orb2X - 440,
            top: orb2Y - 440,
            width: 880,
            height: 880,
            borderRadius: "50%",
            background: "radial-gradient(circle, rgba(56,189,248,0.26) 0%, rgba(129,140,248,0.16) 44%, rgba(255,255,255,0) 70%)",
          }}
        />
        {/* 大号杂志艺术水印编号 */}
        <div
          style={{
            position: "absolute",
            right: -30,
            bottom: -40,
            fontSize: Math.round(height * 0.34),
            fontWeight: 900,
            fontFamily: FONT_SANS,
            color: "rgba(15,23,42,0.045)",
            letterSpacing: -12,
            lineHeight: 0.85,
          }}
        >
          2026
        </div>
        {/* 精密细点阵 + 斜向网格 + 边角排版标尺 + 流动折线 */}
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <pattern id="paper-dots" width="28" height="28" patternUnits="userSpaceOnUse">
              <circle cx="2" cy="2" r="1.4" fill="rgba(15,23,42,0.14)" />
            </pattern>
            <pattern id="paper-diag" width="60" height="60" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
              <line x1="0" y1="0" x2="0" y2="60" stroke="rgba(15,23,42,0.045)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#paper-dots)" />
          <rect width={width} height={height} fill="url(#paper-diag)" />
          {/* 顶部/底部装饰细波浪 */}
          <path
            d={`M ${-240 + waveShift} ${height * 0.14} Q ${width * 0.25} ${height * 0.11} ${width * 0.5} ${height * 0.14} T ${width + 240} ${height * 0.14}`}
            fill="none"
            stroke="rgba(234,88,12,0.22)"
            strokeWidth={2.5}
            strokeDasharray="10 8"
          />
          {/* 左右杂志排版刻度尺 */}
          {Array.from({ length: 16 }).map((_, i) => {
            const ry = height * 0.14 + i * (height * 0.045);
            return (
              <g key={`ruler-${i}`} opacity={0.28}>
                <line x1={18} y1={ry} x2={i % 4 === 0 ? 36 : 26} y2={ry} stroke="#0F172A" strokeWidth={1.5} />
                <line x1={width - 18} y1={ry} x2={width - (i % 4 === 0 ? 36 : 26)} y2={ry} stroke="#0F172A" strokeWidth={1.5} />
              </g>
            );
          })}
          {Array.from({ length: 16 }).map((_, i) => {
            const px = ((i * 197 + 90) % (width - 120)) + Math.sin(t * 0.9 + i) * 18;
            const py = ((i * 149 + 70) % (height - 140)) + Math.cos(t * 0.8 + i) * 14;
            return i % 2 === 0 ? (
              <circle key={i} cx={px} cy={py} r={7 + (i % 4) * 3} fill="none" stroke={i % 4 === 0 ? "#EA580C" : accent} strokeOpacity={0.35} strokeWidth={2.2} />
            ) : (
              <g key={i} transform={`translate(${px},${py}) rotate(${t * 25 + i * 30})`} opacity={0.36}>
                <line x1={-8} y1={0} x2={8} y2={0} stroke={secondary} strokeWidth={2.2} />
                <line x1={0} y1={-8} x2={0} y2={8} stroke={secondary} strokeWidth={2.2} />
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  if (variant === "retro_magazine_fx") {
    const marqueeOffset = (frame * 3.2) % 900;
    const marqueeText = "CREATIVE LAB  ✦  VIBEMOTION  ✦  FRAME BY FRAME  ✦  NEW WAVE 2026  ✦  ";
    return (
      <AbsoluteFill
        style={{
          background: "radial-gradient(circle at 22% 24%, #25152E 0%, #110C18 52%, #09090D 100%)",
          overflow: "hidden",
          pointerEvents: "none",
        }}
      >
        {/* 焦糖橙 + 荧光酸绿撞色氛围光斑 */}
        <div
          style={{
            position: "absolute",
            left: width * (0.14 + Math.sin(t * 0.8) * 0.06) - 340,
            top: height * (0.28 + Math.cos(t * 0.6) * 0.05) - 340,
            width: 680,
            height: 680,
            borderRadius: "50%",
            background: "radial-gradient(circle, rgba(255,94,58,0.28) 0%, rgba(255,94,58,0) 68%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: width * (0.82 + Math.cos(t * 0.7) * 0.06) - 360,
            top: height * (0.72 + Math.sin(t * 0.7) * 0.05) - 360,
            width: 720,
            height: 720,
            borderRadius: "50%",
            background: "radial-gradient(circle, rgba(190,242,100,0.22) 0%, rgba(190,242,100,0) 68%)",
          }}
        />
        {/* 顶部/底部潮流杂志英文跑马灯条带 */}
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            right: 0,
            height: 36,
            background: "#BEF264",
            color: "#09090D",
            display: "flex",
            alignItems: "center",
            overflow: "hidden",
            fontFamily: FONT_MONO,
            fontWeight: 900,
            fontSize: 15,
            letterSpacing: 2.5,
            whiteSpace: "nowrap",
          }}
        >
          <div style={{ transform: `translateX(${-marqueeOffset}px)` }}>
            {marqueeText.repeat(5)}
          </div>
        </div>
        <div
          style={{
            position: "absolute",
            bottom: 0,
            left: 0,
            right: 0,
            height: 28,
            background: "#FF5E3A",
            color: "#FFF",
            display: "flex",
            alignItems: "center",
            overflow: "hidden",
            fontFamily: FONT_MONO,
            fontWeight: 800,
            fontSize: 13,
            letterSpacing: 3,
            whiteSpace: "nowrap",
          }}
        >
          <div style={{ transform: `translateX(${marqueeOffset - 900}px)` }}>
            {marqueeText.repeat(5)}
          </div>
        </div>
        {/* 斜向半调条纹与漂浮霓虹几何 */}
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <pattern id="mag-grid" width="48" height="48" patternUnits="userSpaceOnUse">
              <path d="M 48 0 L 0 0 0 48" fill="none" stroke="rgba(255,255,255,0.055)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#mag-grid)" />
          {Array.from({ length: 14 }).map((_, i) => {
            const x = ((i * 181 + 80) % (width - 100)) + Math.sin(t * 1.1 + i) * 16;
            const y = ((i * 137 + 90) % (height - 160)) + Math.cos(t * 0.9 + i) * 14;
            const col = i % 3 === 0 ? "#BEF264" : i % 3 === 1 ? "#FF5E3A" : "#38BDF8";
            return (
              <g key={i} transform={`translate(${x},${y}) rotate(${t * 32 + i * 40})`} opacity={0.45}>
                {i % 2 === 0 ? (
                  <rect x={-7} y={-7} width={14} height={14} fill="none" stroke={col} strokeWidth={2} />
                ) : (
                  <path d="M 0 -9 L 2.5 -2.5 L 9 0 L 2.5 2.5 L 0 9 L -2.5 2.5 L -9 0 L -2.5 -2.5 Z" fill={col} />
                )}
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  if (variant === "kinetic_data_fx") {
    const wavePhase = t * 1.8;
    const makeWave = (baseY: number, amp: number, freq: number, phaseOffset: number) => {
      const pts: string[] = [];
      for (let x = 0; x <= width; x += 60) {
        const y = baseY + Math.sin((x / width) * Math.PI * freq + wavePhase + phaseOffset) * amp;
        pts.push(`${x === 0 ? "M" : "L"} ${x} ${y.toFixed(1)}`);
      }
      return pts.join(" ");
    };
    return (
      <AbsoluteFill
        style={{
          background: "radial-gradient(circle at 75% 20%, #1E1B4B 0%, #0F1028 52%, #070816 100%)",
          overflow: "hidden",
          pointerEvents: "none",
        }}
      >
        <div
          style={{
            position: "absolute",
            left: width * 0.12 - 300,
            top: height * 0.68 - 300,
            width: 600,
            height: 600,
            borderRadius: "50%",
            background: "radial-gradient(circle, rgba(34,211,238,0.22) 0%, rgba(34,211,238,0) 68%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: width * 0.85 - 320,
            top: height * 0.22 - 320,
            width: 640,
            height: 640,
            borderRadius: "50%",
            background: "radial-gradient(circle, rgba(168,85,247,0.26) 0%, rgba(168,85,247,0) 68%)",
          }}
        />
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <pattern id="data-grid" width="44" height="44" patternUnits="userSpaceOnUse">
              <path d="M 44 0 L 0 0 0 44" fill="none" stroke="rgba(167,139,250,0.08)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#data-grid)" />
          {/* 3 条流动等高线波浪 */}
          <path d={makeWave(height * 0.72, 26, 3.2, 0)} fill="none" stroke="#22D3EE" strokeOpacity={0.28} strokeWidth={2} />
          <path d={makeWave(height * 0.76, 34, 2.4, 1.4)} fill="none" stroke="#A855F7" strokeOpacity={0.24} strokeWidth={2} />
          <path d={makeWave(height * 0.8, 22, 4.0, 2.8)} fill="none" stroke="#F472B6" strokeOpacity={0.2} strokeWidth={1.6} />
          {/* 漂浮发光节点 */}
          {Array.from({ length: 18 }).map((_, i) => {
            const x = ((i * 157 + 70) % width) + Math.sin(t + i) * 14;
            const y = ((i * 113 + 60) % (height * 0.82)) + Math.cos(t * 0.9 + i) * 12;
            return <circle key={i} cx={x} cy={y} r={2.5 + (i % 3)} fill={i % 2 === 0 ? "#22D3EE" : "#C084FC"} fillOpacity={0.5} />;
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  if (variant === "blueprint_grid_fx") {
    const scanY = ((frame * 5) % (height + 240)) - 120;
    return (
      <AbsoluteFill style={{ background: "radial-gradient(circle at 25% 20%, #13223D 0%, #09101E 65%, #060A14 100%)", overflow: "hidden", pointerEvents: "none" }}>
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: scanY,
            height: 120,
            background: "linear-gradient(180deg, rgba(56,189,248,0) 0%, rgba(56,189,248,0.14) 50%, rgba(56,189,248,0) 100%)",
          }}
        />
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <pattern id="bp-grid-sm" width="40" height="40" patternUnits="userSpaceOnUse">
              <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(56,189,248,0.1)" strokeWidth="1" />
            </pattern>
            <pattern id="bp-grid-lg" width="200" height="200" patternUnits="userSpaceOnUse">
              <path d="M 200 0 L 0 0 0 200" fill="none" stroke="rgba(56,189,248,0.22)" strokeWidth="1.5" />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#bp-grid-sm)" />
          <rect width={width} height={height} fill="url(#bp-grid-lg)" />
          {Array.from({ length: 18 }).map((_, i) => {
            const x = ((i * 173 + 60) % width) + Math.sin(t + i) * 14;
            const y = ((i * 131 + 80) % height) + Math.cos(t * 0.8 + i) * 12;
            return <circle key={i} cx={x} cy={y} r={2.5 + (i % 3)} fill={i % 2 === 0 ? accent : secondary} fillOpacity={0.45} />;
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  if (variant === "cyber_comic_fx") {
    const cx = width * 0.5;
    const cy = height * 0.44;
    return (
      <AbsoluteFill style={{ background: "radial-gradient(circle at 50% 44%, #2B1055 0%, #15092E 58%, #090418 100%)", overflow: "hidden", pointerEvents: "none" }}>
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <pattern id="cyber-comic-dots" width="12" height="12" patternUnits="userSpaceOnUse">
              <circle cx="4" cy="4" r="2.2" fill="rgba(34,211,238,0.18)" />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#cyber-comic-dots)" />
          {Array.from({ length: 44 }).map((_, i) => {
            const angle = (i / 44) * Math.PI * 2 + Math.sin(t * 3.2 + i) * 0.025;
            const innerR = Math.min(width, height) * (0.28 + (i % 3) * 0.05);
            const outerR = Math.max(width, height) * 0.96;
            const x1 = cx + Math.cos(angle) * innerR;
            const y1 = cy + Math.sin(angle) * innerR;
            const x2 = cx + Math.cos(angle) * outerR;
            const y2 = cy + Math.sin(angle) * outerR;
            return (
              <line
                key={i}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                stroke={i % 2 === 0 ? "#FF2E63" : "#22D3EE"}
                strokeOpacity={i % 3 === 0 ? 0.52 : 0.25}
                strokeWidth={i % 4 === 0 ? 5.5 : 2.2}
              />
            );
          })}
          {[
            [width * 0.08, height * 0.14],
            [width * 0.92, height * 0.16],
            [width * 0.09, height * 0.78],
            [width * 0.91, height * 0.76],
          ].map(([sx, sy], idx) => {
            const s = 1 + Math.sin(t * 6 + idx * 1.5) * 0.22;
            return (
              <g key={idx} transform={`translate(${sx},${sy}) scale(${s}) rotate(${t * 35 + idx * 20})`}>
                <path d="M 0 -22 L 6 -6 L 22 0 L 6 6 L 0 22 L -6 6 L -22 0 L -6 -6 Z" fill={idx % 2 === 0 ? "#FACC15" : "#22D3EE"} stroke="#090418" strokeWidth={2.5} />
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  if (variant === "comic_burst_fx") {
    const cx = width * 0.5;
    const cy = height * 0.44;
    return (
      <AbsoluteFill style={{ background: "radial-gradient(circle at 50% 44%, #FFFDF0 0%, #FEF3C7 55%, #FDE68A 100%)", overflow: "hidden", pointerEvents: "none" }}>
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <pattern id="comic-dots-fx" width="12" height="12" patternUnits="userSpaceOnUse">
              <circle cx="4" cy="4" r="2.4" fill="rgba(255,46,99,0.2)" />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#comic-dots-fx)" />
          {Array.from({ length: 44 }).map((_, i) => {
            const angle = (i / 44) * Math.PI * 2 + Math.sin(t * 2.8 + i) * 0.02;
            const innerR = Math.min(width, height) * (0.28 + (i % 3) * 0.05);
            const outerR = Math.max(width, height) * 0.95;
            const x1 = cx + Math.cos(angle) * innerR;
            const y1 = cy + Math.sin(angle) * innerR;
            const x2 = cx + Math.cos(angle) * outerR;
            const y2 = cy + Math.sin(angle) * outerR;
            return (
              <line
                key={i}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                stroke={i % 3 === 0 ? "#FF2E63" : "#0F172A"}
                strokeOpacity={i % 3 === 0 ? 0.34 : 0.16}
                strokeWidth={i % 4 === 0 ? 5 : 2}
              />
            );
          })}
          {[
            [width * 0.08, height * 0.14],
            [width * 0.92, height * 0.16],
            [width * 0.09, height * 0.78],
            [width * 0.91, height * 0.76],
          ].map(([sx, sy], idx) => {
            const s = 1 + Math.sin(t * 5 + idx * 1.5) * 0.2;
            return (
              <g key={idx} transform={`translate(${sx},${sy}) scale(${s}) rotate(${t * 30 + idx * 20})`}>
                <path d="M 0 -20 L 5 -5 L 20 0 L 5 5 L 0 20 L -5 5 L -20 0 L -5 -5 Z" fill={idx % 2 === 0 ? "#FF2E63" : "#00E5FF"} stroke="#0F172A" strokeWidth={2} />
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  // studio_dark_fx
  const gx1 = width * (0.2 + Math.sin(t * 0.65) * 0.08);
  const gy1 = height * (0.22 + Math.cos(t * 0.5) * 0.07);
  const gx2 = width * (0.8 + Math.cos(t * 0.55) * 0.08);
  const gy2 = height * (0.76 + Math.sin(t * 0.6) * 0.07);
  return (
    <AbsoluteFill style={{ background: "linear-gradient(155deg, #090E1B 0%, #0E172A 55%, #070B14 100%)", overflow: "hidden", pointerEvents: "none" }}>
      <div
        style={{
          position: "absolute",
          left: gx1 - 360,
          top: gy1 - 360,
          width: 720,
          height: 720,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(56,189,248,0.2) 0%, rgba(56,189,248,0) 68%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: gx2 - 380,
          top: gy2 - 380,
          width: 760,
          height: 760,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(129,140,248,0.18) 0%, rgba(16,185,129,0.08) 45%, rgba(0,0,0,0) 70%)",
        }}
      />
      <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
        {Array.from({ length: 24 }).map((_, i) => {
          const x = ((i * 151 + 40) % width) + Math.sin(t * 0.7 + i) * 16;
          const y = ((i * 107 + 30) % height) - ((frame * (0.5 + (i % 3) * 0.3)) % height);
          const wrapY = y < 0 ? y + height : y;
          return <circle key={i} cx={x} cy={wrapY} r={1.8 + (i % 4) * 1.1} fill={i % 2 === 0 ? accent : secondary} fillOpacity={0.32} />;
        })}
      </svg>
    </AbsoluteFill>
  );
};
