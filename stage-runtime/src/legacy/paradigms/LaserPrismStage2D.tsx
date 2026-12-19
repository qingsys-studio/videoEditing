/**
 * 大师级范式 8：全息镭射炫酷大片（LaserPrismStage2D）
 * - 底层运行真 GLSL 薄膜干涉全息镭射 + 体积光束着色器（随 BGM 真实节拍呼吸脉冲）
 * - 4 种正交构图骨架变体（左图右字 / 右图左字 / 居中巨幕 / 对角浮窗），彻底去模板化
 * - 实时音频频谱波形条 + 折光全息边框 + 100% 像素级锐利原图展示
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ShaderBackdropCanvas } from "../shaders/ShaderBackdropCanvas.js";
import { computeBeatPulse, hashSeed, resolveLaserPalette, resolveLayoutVariant } from "./layoutVariants.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "./types.js";

export const LaserPrismStage2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "全息光影 · 破界视觉");
  const subline = String(props.subline || "HOLOGRAPHIC PRISM · AUDIO REACTIVE");
  const urls = extractScreenshotUrls(spec);

  const layout = resolveLayoutVariant(spec);
  const palette = resolveLaserPalette(spec);
  const beatPulse = computeBeatPulse(frame, fps, spec);
  const seed = (hashSeed(String(spec.shot_id || "S01") + headline) % 100) / 100;
  const t = frame / Math.max(1, fps);

  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
  const imgEnter = spring({ frame: Math.max(0, frame - 5), fps, config: { damping: 15, stiffness: 110 } });
  const beatScale = 1 + beatPulse * 0.024;
  const isRightMedia = layout === "split_left" || layout === "diagonal_float";
  const isCenterHero = layout === "center_hero";

  return (
    <AbsoluteFill style={{ overflow: "hidden", fontFamily: FONT_SANS, backgroundColor: "#060712" }}>
      {/* 底层：实时 GLSL 全息镭射薄膜干涉着色器 */}
      <ShaderBackdropCanvas theme="holographic_laser" beatPulse={beatPulse} seed={seed} />

      {/* 极细光学刻度边框与四角取景十字 */}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 2 }}>
        <rect
          x={28}
          y={24}
          width={width - 56}
          height={height - 48}
          rx={16}
          fill="none"
          stroke={palette.accent}
          strokeOpacity={0.22 + beatPulse * 0.25}
          strokeWidth={1.5}
        />
        {/* 实时音频脉冲频谱条（右下/顶部遥测感） */}
        {Array.from({ length: 24 }).map((_, i) => {
          const barW = 5;
          const gap = 5;
          const bx = width - 48 - (24 - i) * (barW + gap);
          const wave = Math.abs(Math.sin(t * 7.5 + i * 0.65));
          const bh = 8 + wave * (14 + beatPulse * 28);
          return (
            <rect
              key={i}
              x={bx}
              y={54 - bh / 2}
              width={barW}
              height={bh}
              rx={2.5}
              fill={i % 2 === 0 ? palette.accent : palette.highlight}
              fillOpacity={0.55 + beatPulse * 0.4}
            />
          );
        })}
      </svg>

      {/* 文本区块：根据构图变体动态切换位置 */}
      <div
        style={{
          position: "absolute",
          left: isCenterHero ? width * 0.08 : isRightMedia ? width * 0.055 : width * 0.54,
          top: isCenterHero ? height * 0.065 : height * 0.18,
          width: isCenterHero ? width * 0.84 : width * 0.41,
          textAlign: isCenterHero ? "center" : "left",
          display: "flex",
          flexDirection: "column",
          alignItems: isCenterHero ? "center" : "flex-start",
          gap: 14,
          transform: `translateY(${interpolate(enter, [0, 1], [32, 0])}px)`,
          opacity: enter,
          zIndex: 5,
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 8,
            padding: "5px 14px",
            borderRadius: 999,
            background: "rgba(15,23,42,0.55)",
            border: `1px solid ${palette.accent}`,
            color: palette.accent,
            fontFamily: FONT_MONO,
            fontSize: 13,
            fontWeight: 700,
            letterSpacing: 2.2,
            boxShadow: `0 0 ${14 + beatPulse * 18}px ${palette.accent}55`,
          }}
        >
          <span>◆</span>
          <span>{subline}</span>
        </div>

        <div
          style={{
            fontSize: Math.round(height * (isCenterHero ? 0.054 : 0.066)),
            fontWeight: 900,
            lineHeight: 1.12,
            letterSpacing: -1,
            background: `linear-gradient(105deg, #FFFFFF 0%, ${palette.accent} 48%, ${palette.highlight} 100%)`,
            WebkitBackgroundClip: "text",
            color: "transparent",
            transform: `scale(${beatScale})`,
            transformOrigin: isCenterHero ? "center center" : "left center",
          }}
        >
          {headline}
        </div>
      </div>

      {/* 高清原图容器：液态全息折射边框，画面本体 100% 锐利无滤镜 */}
      {urls[0] ? (
        <div
          style={{
            position: "absolute",
            left: isCenterHero ? width * 0.16 : isRightMedia ? width * 0.5 : width * 0.055,
            top: isCenterHero ? height * 0.25 : layout === "diagonal_float" ? height * 0.15 : height * 0.19,
            width: isCenterHero ? width * 0.68 : width * 0.445,
            height: isCenterHero ? height * 0.52 : height * 0.56,
            borderRadius: 18,
            padding: 3,
            background: `linear-gradient(${120 + frame * 1.4}deg, ${palette.accent}, ${palette.secondary}, ${palette.highlight}, ${palette.accent})`,
            boxShadow: `0 24px 64px rgba(0,0,0,0.65), 0 0 ${24 + beatPulse * 30}px ${palette.secondary}55`,
            transform: `translateY(${interpolate(imgEnter, [0, 1], [42, 0])}px) scale(${interpolate(imgEnter, [0, 1], [0.92, 1])}) rotate(${layout === "diagonal_float" ? -1.4 : 0}deg)`,
            opacity: imgEnter,
            zIndex: 4,
          }}
        >
          <div style={{ width: "100%", height: "100%", borderRadius: 15, overflow: "hidden", background: "#05070F" }}>
            <img
              src={urls[0]}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                imageRendering: "auto",
              }}
            />
          </div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
