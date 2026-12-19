/**
 * 大师级范式 9：青山绿水 · 东方水墨意境（ZenInkStage2D）
 * - 底层运行真 GLSL 千里江山四层青绿山水视差 + 流动水墨云雾 + 宣纸纹理着色器
 * - 飘落竹叶/金粉粒子 + 竖排/横排衬线书法大字 + 朱砂红印章
 * - 极简留白画框承托 100% 像素级锐利原图，自带高级东方留白与克制呼吸感
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ShaderBackdropCanvas } from "../shaders/ShaderBackdropCanvas.js";
import { computeBeatPulse, hashSeed, resolveLayoutVariant, resolveZenSeal } from "./layoutVariants.js";
import { extractScreenshotUrls, FONT_SERIF, type ParadigmSceneProps } from "./types.js";

export const ZenInkStage2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "千里江山 · 意境新生");
  const subline = String(props.subline || "东方美学 · 极简留白");
  const urls = extractScreenshotUrls(spec);

  const layout = resolveLayoutVariant(spec);
  const seal = resolveZenSeal(spec);
  const beatPulse = computeBeatPulse(frame, fps, spec);
  const seed = (hashSeed(String(spec.shot_id || "S01") + headline) % 100) / 100;
  const t = frame / Math.max(1, fps);

  const titleIn = spring({ frame, fps, config: { damping: 20, stiffness: 75 } });
  const frameIn = spring({ frame: Math.max(0, frame - 8), fps, config: { damping: 18, stiffness: 80 } });
  const isVerticalRight = layout === "split_left" || layout === "center_hero";

  return (
    <AbsoluteFill style={{ overflow: "hidden", fontFamily: FONT_SERIF, backgroundColor: "#E8E6DC" }}>
      {/* 底层：千里江山青绿水墨 GLSL 着色器 */}
      <ShaderBackdropCanvas theme="ink_wash_landscape" beatPulse={beatPulse} seed={seed} />

      {/* 飘落金粉与竹叶粒子（轻盈呼吸感） */}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 3 }}>
        {Array.from({ length: 16 }).map((_, i) => {
          const px = ((i * 157 + frame * (0.9 + (i % 3) * 0.45)) % (width + 120)) - 60;
          const py = ((i * 97 + frame * (0.5 + (i % 4) * 0.25) + Math.sin(t * 1.4 + i) * 28) % (height * 0.85));
          const rot = t * 28 + i * 45;
          return (
            <g key={i} transform={`translate(${px.toFixed(1)},${py.toFixed(1)}) rotate(${rot.toFixed(1)})`} opacity={0.45}>
              {i % 3 === 0 ? (
                <ellipse cx={0} cy={0} rx={9} ry={3} fill="#1E4D45" />
              ) : (
                <circle cx={0} cy={0} r={2.2 + (i % 2)} fill="#D97706" />
              )}
            </g>
          );
        })}
      </svg>

      {/* 东方画框高清原图（卷轴式素雅边框 + 100% 锐利） */}
      {urls[0] ? (
        <div
          style={{
            position: "absolute",
            left: isVerticalRight ? width * 0.065 : width * 0.36,
            top: height * 0.12,
            width: width * 0.56,
            height: height * 0.62,
            padding: 12,
            background: "rgba(248, 245, 236, 0.9)",
            border: "1.5px solid rgba(15, 42, 46, 0.28)",
            boxShadow: "0 24px 60px rgba(8, 25, 29, 0.28)",
            transform: `translateY(${interpolate(frameIn, [0, 1], [28, 0])}px)`,
            opacity: frameIn,
            zIndex: 4,
          }}
        >
          <div style={{ width: "100%", height: "100%", overflow: "hidden", background: "#0F2226" }}>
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

      {/* 竖排书法衬线标题 + 朱砂红印章 */}
      <div
        style={{
          position: "absolute",
          right: isVerticalRight ? width * 0.075 : undefined,
          left: isVerticalRight ? undefined : width * 0.08,
          top: height * 0.13,
          display: "flex",
          flexDirection: "row-reverse",
          alignItems: "flex-start",
          gap: 22,
          opacity: titleIn,
          transform: `translateY(${interpolate(titleIn, [0, 1], [24, 0])}px)`,
          zIndex: 5,
        }}
      >
        {/* 主标题竖排 */}
        <div
          style={{
            writingMode: "vertical-rl",
            fontSize: Math.round(height * 0.062),
            fontWeight: 900,
            color: "#0E2428",
            letterSpacing: 10,
            lineHeight: 1.25,
            textShadow: "0 2px 16px rgba(248,245,236,0.92)",
          }}
        >
          {headline}
        </div>

        {/* 副标题竖排 + 朱砂方印 */}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 18, paddingTop: 12 }}>
          <div
            style={{
              writingMode: "vertical-rl",
              fontSize: Math.round(height * 0.022),
              color: "#2C4C4E",
              letterSpacing: 6,
              fontWeight: 700,
              padding: "10px 6px",
              background: "rgba(248,245,236,0.68)",
              borderRadius: 4,
            }}
          >
            {subline}
          </div>
          {/* 朱砂印章 */}
          <div
            style={{
              width: 44,
              height: 44,
              borderRadius: 4,
              border: "2.5px solid #B91C1C",
              background: "rgba(185, 28, 28, 0.9)",
              color: "#FEF2F2",
              fontSize: 16,
              fontWeight: 900,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              lineHeight: 1.05,
              textAlign: "center",
              boxShadow: "0 4px 12px rgba(185,28,28,0.3)",
            }}
          >
            {seal}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
