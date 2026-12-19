/**
 * EditorialPaperCanvas2D（editorial_paper_canvas）：暖米白手稿无限画布。
 * 对标高级 Vibe-Motion 杂志手稿质感：暖米纸肌理 + 柔和模糊数学/代码手稿底纹 +
 * 去边框纯物理投影悬浮卡片流 + 速度阈值光学动态模糊，彻底解决白底截图与黑背景割裂问题。
 */

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";
import { OpticalCinemaShell, type OpticalShellConfig } from "./OpticalCinemaShell.js";

const MANUSCRIPT_FORMULAS = [
  "∇ · E = ρ / ε₀",
  "count(w₁, w₂)  →  sync(uv_map)",
  "x₀ ≈ (xₜ − √(1 − ᾱₜ) ε_θ) / √ᾱₜ",
  "lerp(canvas_2d, mesh_3d, spring(t))",
  "P(y | x) = exp(s_y) / Σ exp(s_j)",
  "mesh.material.map = fabricTexture",
  "def clamp01(v): return max(0.0, min(1.0, v))",
  "M_world = T(p) · R(q) · S(1.0)",
];

export const EditorialPaperCanvas2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;
  const imgs = extractScreenshotUrls(spec);
  const optShell = (p.optical_shell || { motion_blur_px: 3, rack_focus: "none", foreground_prop: "none" }) as OpticalShellConfig;

  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const cardCount = Math.max(2, Math.min(4, imgs.length || 2));

  // 在宽阔暖白手稿画布上依次滑行展示多张去框悬浮卡片
  const stops = Array.from({ length: cardCount }, (_, i) => ({
    x: i * 980,
    y: (i % 2 === 0 ? -70 : 75),
    scale: i === 0 ? 1.04 : 1.08,
  }));

  const seg = progress * Math.max(1, cardCount - 1);
  const i0 = Math.min(cardCount - 1, Math.floor(seg));
  const i1 = Math.min(cardCount - 1, i0 + 1);
  const frac = seg - i0;
  const smooth = frac * frac * (3 - 2 * frac);

  const camX = stops[i0].x + (stops[i1].x - stops[i0].x) * smooth;
  const camY = stops[i0].y + (stops[i1].y - stops[i0].y) * smooth;
  const camScale = stops[i0].scale + (stops[i1].scale - stops[i0].scale) * smooth;

  const prevProg = Math.max(0, (frame - 1) / Math.max(1, durationInFrames - 1));
  const prevSeg = prevProg * Math.max(1, cardCount - 1);
  const pi0 = Math.min(cardCount - 1, Math.floor(prevSeg));
  const pi1 = Math.min(cardCount - 1, pi0 + 1);
  const pFrac = prevSeg - pi0;
  const pSmooth = pFrac * pFrac * (3 - 2 * pFrac);
  const prevX = stops[pi0].x + (stops[pi1].x - stops[pi0].x) * pSmooth;
  const velX = Math.abs(camX - prevX) > 22 ? (camX - prevX) * 0.45 : 0;

  const cardW = Math.round(width * 0.56);
  const cardH = Math.round(height * 0.56);

  return (
    <OpticalCinemaShell config={optShell} velocityX={velX} velocityY={0}>
      <AbsoluteFill
        style={{
          background: "radial-gradient(circle at 42% 35%, #FAF7F1 0%, #F1ECE1 62%, #E7E0D3 100%)",
          overflow: "hidden",
          fontFamily: FONT_SANS,
        }}
      >
        {/* 柔和手稿数学与算法底纹层（随镜头轻微视差移动） */}
        <AbsoluteFill
          style={{
            transform: `translate(${(-camX * 0.25).toFixed(1)}px, ${(-camY * 0.25).toFixed(1)}px)`,
            opacity: 0.28,
            pointerEvents: "none",
          }}
        >
          {MANUSCRIPT_FORMULAS.map((txt, idx) => (
            <div
              key={idx}
              style={{
                position: "absolute",
                left: (idx % 4) * 620 + 60,
                top: Math.floor(idx / 4) * 460 + 90 + (idx % 2) * 110,
                fontFamily: FONT_MONO,
                fontSize: idx % 3 === 0 ? 34 : 24,
                fontStyle: "italic",
                color: "#334155",
                letterSpacing: 1.5,
                filter: idx % 2 === 0 ? "blur(0.6px)" : "none",
                whiteSpace: "nowrap",
              }}
            >
              {txt}
            </div>
          ))}
        </AbsoluteFill>

        {/* 无限暖白画布悬浮卡片（零硬边框、纯柔和自然阴影） */}
        <AbsoluteFill
          style={{
            transform: `translate(${(width * 0.5 - camX).toFixed(1)}px, ${(height * 0.45 - camY).toFixed(1)}px) scale(${camScale.toFixed(4)})`,
            transformOrigin: "0 0",
          }}
        >
          {stops.map((st, idx) => {
            const imgUrl = imgs[idx % Math.max(1, imgs.length)] || "";
            const enter = spring({ frame: Math.max(0, frame - idx * 4), fps, config: { damping: 16, stiffness: 110 } });
            const tilt = idx % 2 === 0 ? -1.4 : 1.2;
            return (
              <div
                key={idx}
                style={{
                  position: "absolute",
                  left: st.x - cardW * 0.5,
                  top: st.y - cardH * 0.5,
                  width: cardW,
                  height: cardH,
                  borderRadius: 18,
                  overflow: "hidden",
                  backgroundColor: "#FFFFFF",
                  boxShadow: "0 36px 88px rgba(15, 23, 42, 0.16), 0 6px 20px rgba(15, 23, 42, 0.08)",
                  transform: `rotate(${tilt}deg) scale(${interpolate(enter, [0, 1], [0.92, 1]).toFixed(4)})`,
                  opacity: enter,
                }}
              >
                {imgUrl ? (
                  <Img src={imgUrl} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                ) : (
                  <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#475569", fontSize: 28, fontWeight: 800 }}>
                    {String(p.headline || "EDITORIAL CANVAS")}
                  </div>
                )}
              </div>
            );
          })}
        </AbsoluteFill>
      </AbsoluteFill>
    </OpticalCinemaShell>
  );
};
