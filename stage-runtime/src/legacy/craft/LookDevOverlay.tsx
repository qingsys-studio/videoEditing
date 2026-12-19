/**
 * 全局后期光影合成层（LookDevOverlay — 三层空间景深升级版）。
 * 背景层包含：
 * 1. 动态透视网格线（Perspective Grid）
 * 2. 双层错位缓慢漂移的径向氛围光斑
 * 3. 确定性微粒景深散景（Depth Bokeh）
 * 4. 顶部微辉光（Bloom）+ 动态 SVG 胶片颗粒（Film Grain）
 */

import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import type { LookDevPresetType } from "../types.js";

export interface LookDevOverlayProps {
  preset?: LookDevPresetType | string;
  accentColor?: string;
  children: React.ReactNode;
}

const BOKEH_PARTICLES = Array.from({ length: 18 }, (_, i) => ({
  id: i,
  xPct: ((i * 37 + 11) % 92) + 4,
  baseYPct: ((i * 53 + 7) % 96) + 2,
  size: i % 3 === 0 ? 22 + (i % 4) * 8 : 7 + (i % 5) * 3,
  speed: 6 + (i % 5) * 2.5,
  blur: i % 3 === 0 ? 6 : 1.5,
  alpha: i % 3 === 0 ? 0.22 : 0.36,
}));

export const LookDevOverlay: React.FC<LookDevOverlayProps> = ({
  preset = "obsidian_neon_dark",
  accentColor = "#38BDF8",
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const norm = String(preset).toLowerCase();
  const isLight = norm.includes("light") || norm.includes("alabaster") || norm.includes("atelier");

  const t = frame / Math.max(1, fps);
  const glow1X = 50 + Math.sin(t * 0.85) * 18;
  const glow1Y = 34 + Math.cos(t * 0.65) * 12;
  const glow2X = 48 - Math.cos(t * 0.7) * 22;
  const glow2Y = 72 + Math.sin(t * 0.6) * 10;
  const gridShift = (frame * 2.4) % 72;
  const grainSeed = (frame * 17) % 100;

  // 深空暗调边缘保持安全亮度（luma > 28），兼具高对比电影质感且绝不误触黑边检测
  const bgStyle = isLight
    ? `radial-gradient(circle at ${glow1X.toFixed(1)}% ${glow1Y.toFixed(1)}%, #FFFFFF 0%, #F4F5F7 55%, #E5E7EB 100%)`
    : `radial-gradient(circle at ${glow1X.toFixed(1)}% ${glow1Y.toFixed(1)}%, #223252 0%, #182338 56%, #151E30 100%)`;

  const gridLineColor = isLight ? "rgba(15, 23, 42, 0.08)" : `${accentColor}26`;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        background: bgStyle,
        color: isLight ? "#111827" : "#F8FAFC",
        fontFamily: '"Inter", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif',
        WebkitFontSmoothing: "antialiased",
        textRendering: "optimizeLegibility",
      }}
    >
      {/* Layer 1A: 双层漂移径向光斑 */}
      <div
        style={{
          position: "absolute",
          inset: "-18%",
          background: isLight
            ? `radial-gradient(circle at ${glow1X.toFixed(1)}% ${glow1Y.toFixed(1)}%, ${accentColor}22 0%, transparent 48%), radial-gradient(circle at ${glow2X.toFixed(1)}% ${glow2Y.toFixed(1)}%, #818CF81C 0%, transparent 45%)`
            : `radial-gradient(circle at ${glow1X.toFixed(1)}% ${glow1Y.toFixed(1)}%, ${accentColor}38 0%, transparent 50%), radial-gradient(circle at ${glow2X.toFixed(1)}% ${glow2Y.toFixed(1)}%, #818CF830 0%, transparent 48%)`,
          pointerEvents: "none",
          zIndex: 0,
        }}
      />

      {/* Layer 1B: 动态 3D 透视空间网格（Perspective Grid） */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          perspective: 760,
          overflow: "hidden",
          pointerEvents: "none",
          zIndex: 1,
          WebkitMaskImage:
            "radial-gradient(ellipse 85% 78% at 50% 58%, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.35) 60%, transparent 100%)",
          maskImage:
            "radial-gradient(ellipse 85% 78% at 50% 58%, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.35) 60%, transparent 100%)",
        }}
      >
        <div
          style={{
            position: "absolute",
            left: "-35%",
            right: "-35%",
            top: "12%",
            bottom: "-45%",
            transform: `rotateX(62deg) translateY(${gridShift.toFixed(1)}px)`,
            backgroundImage: `linear-gradient(to right, ${gridLineColor} 1px, transparent 1px), linear-gradient(to bottom, ${gridLineColor} 1px, transparent 1px)`,
            backgroundSize: "72px 72px",
          }}
        />
      </div>

      {/* Layer 1C: 微粒景深散景（Floating Depth Bokeh） */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          zIndex: 1,
        }}
      >
        {BOKEH_PARTICLES.map((p) => {
          const yPct = (p.baseYPct - t * p.speed + 120) % 112 - 6;
          const xDrift = p.xPct + Math.sin(t * 0.9 + p.id) * 2.2;
          return (
            <div
              key={p.id}
              style={{
                position: "absolute",
                left: `${xDrift.toFixed(2)}%`,
                top: `${yPct.toFixed(2)}%`,
                width: p.size,
                height: p.size,
                borderRadius: "50%",
                background: p.id % 2 === 0 ? accentColor : "#A5B4FC",
                opacity: isLight ? p.alpha * 0.55 : p.alpha,
                filter: `blur(${p.blur}px)`,
              }}
            />
          );
        })}
      </div>

      {/* Layer 2: 主舞台与摄影机内容 */}
      <div style={{ position: "relative", width: "100%", height: "100%", zIndex: 2 }}>
        {children}
      </div>

      {/* Layer 3A: 顶部微辉光（Specular Bloom） */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: isLight
            ? "linear-gradient(180deg, rgba(255,255,255,0.24) 0%, transparent 28%, rgba(15,23,42,0.06) 100%)"
            : `linear-gradient(180deg, ${accentColor}1C 0%, transparent 32%, rgba(15,23,42,0.24) 100%)`,
          mixBlendMode: isLight ? "normal" : "screen",
          pointerEvents: "none",
          zIndex: 4,
        }}
      />

      {/* Layer 3B: 边缘建筑感微光框 */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          boxShadow: isLight
            ? "inset 0 0 80px rgba(15, 23, 42, 0.08)"
            : `inset 0 0 0 2px ${accentColor}2E, inset 0 0 70px rgba(15, 23, 42, 0.25)`,
          pointerEvents: "none",
          zIndex: 5,
        }}
      />

      {/* Layer 3C: 动态 SVG 胶片颗粒（Film Grain） */}
      <svg
        style={{
          position: "absolute",
          inset: 0,
          width: "100%",
          height: "100%",
          opacity: isLight ? 0.045 : 0.065,
          pointerEvents: "none",
          zIndex: 6,
        }}
      >
        <filter id={`vew-grain-${grainSeed}`}>
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.82"
            numOctaves={2}
            seed={grainSeed}
            stitchTiles="stitch"
          />
        </filter>
        <rect width="100%" height="100%" filter={`url(#vew-grain-${grainSeed})`} />
      </svg>
    </div>
  );
};
