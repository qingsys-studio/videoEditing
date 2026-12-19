/**
 * 范式 B：公式/代码白板 + 悬浮高清卡片拼贴墙（collage_board · 高饱满度升级版）。
 * 底层叠加动态极光纸纹与公式流，前景卡片加大占比并带编号角标、动态掠光扫过与主角聚焦景深。
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BackdropFX2D } from "./BackdropFX2D.js";
import { FONT_MONO, FONT_SANS, extractScreenshotUrls, type ParadigmSceneProps } from "./types.js";

const CODE_BG_LINES = [
  "x₀ ≈ (xₜ - √(1 - ᾱₜ)ε_θ) / √ᾱₜ",
  "e^(iπ) + 1 = 0     lerp(a, b, t) = a + (b - a)t",
  "def clamp01(v): return max(0.0, min(1.0, v))",
  "softmax(QKᵀ / √d_k) V   ·   count(w₁, w₂)",
  "t(6t - 15) + 10   ·   spring(damping=16, k=120)",
  "P(y | x) = exp(s_y) / Σ exp(s_j)",
];

export const CollageBoard2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const imgs = extractScreenshotUrls(spec);
  const headline = String(props.headline || props.title || "");
  const subtext = String(props.subtext || "");
  const accent = String(props.accent_color || "#2563EB");

  const cardCount = Math.max(1, imgs.length);
  const safeBottom = spec.reserve_subtitle_zone ? Math.round(height * 0.19) : Math.round(height * 0.06);
  const usableH = height - safeBottom - 104;
  const isPortrait = height > width;

  // 加大卡片视觉占比（饱满紧凑，减少大片空白）
  const cards = (imgs.length > 0 ? imgs : [""]).map((url, idx) => {
    const cols = cardCount === 1 ? 1 : isPortrait ? 2 : Math.min(3, cardCount);
    const rows = Math.ceil(cardCount / cols);
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    const cellW = (width - 72) / cols;
    const cellH = usableH / rows;
    const w = Math.round(Math.min(cellW * 0.94, cardCount === 1 ? width * 0.84 : 620));
    const h = Math.round(Math.min(cellH * 0.88, cardCount === 1 ? usableH * 0.88 : 420));
    const cx = Math.round(36 + cellW * (col + 0.5));
    const cy = Math.round(102 + cellH * (row + 0.5));
    const tilt = cardCount === 1 ? 0 : idx % 2 === 0 ? -1.6 : 1.6;
    return { url, idx, cx, cy, w, h, tilt };
  });

  const prog = frame / Math.max(1, durationInFrames - 1);
  const activeIdx = Math.min(cards.length - 1, Math.floor(prog * cards.length * 1.15));
  const overview = prog > 0.82 || cards.length === 1;
  const focus = cards[activeIdx] || cards[0];
  const camScale = overview
    ? interpolate(prog, [0, 0.2, 0.82, 1], [1.0, 1.03, 1.03, 1.0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 1.09;
  const camX = overview ? 0 : (width * 0.5 - focus.cx) * 0.24;
  const camY = overview ? 0 : (height * 0.45 - focus.cy) * 0.18;

  return (
    <AbsoluteFill style={{ fontFamily: FONT_SANS, overflow: "hidden" }}>
      <BackdropFX2D variant="editorial_paper_fx" accent={accent} secondary="#6366F1" />

      {/* 流动数学公式/代码水印层 */}
      <div style={{ position: "absolute", inset: 0, overflow: "hidden", opacity: 0.14, pointerEvents: "none" }}>
        {Array.from({ length: 12 }).map((_, rowIdx) => (
          <div
            key={rowIdx}
            style={{
              fontFamily: FONT_MONO,
              fontSize: Math.round(Math.min(width, height) * 0.024),
              color: "#0F172A",
              whiteSpace: "nowrap",
              marginTop: 48,
              transform: `translateX(${(rowIdx % 2 === 0 ? -40 : 20) + frame * (rowIdx % 2 === 0 ? -0.45 : 0.32)}px)`,
            }}
          >
            {CODE_BG_LINES[rowIdx % CODE_BG_LINES.length]} &nbsp;&nbsp; {CODE_BG_LINES[(rowIdx + 2) % CODE_BG_LINES.length]}
          </div>
        ))}
      </div>

      {/* 顶部杂志感标头（带强调色竖条 + 徽章） */}
      {headline && (
        <div style={{ position: "absolute", top: 26, left: 42, right: 42, zIndex: 10, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div style={{ width: 6, height: 34, borderRadius: 3, backgroundColor: accent }} />
            <div style={{ fontSize: Math.round(Math.min(width, height) * 0.038), fontWeight: 900, color: "#0F172A", letterSpacing: -0.5 }}>
              {headline}
            </div>
          </div>
          {subtext && (
            <div style={{ padding: "5px 14px", borderRadius: 999, backgroundColor: "rgba(37,99,235,0.1)", border: "1px solid rgba(37,99,235,0.25)", fontSize: 13, fontFamily: FONT_MONO, color: accent, fontWeight: 700 }}>
              {subtext.slice(0, 36)}
            </div>
          )}
        </div>
      )}

      {/* 悬浮高清卡片拼贴层（像素级锐利 + 编号角标 + 动态掠光扫过） */}
      <div style={{ position: "absolute", inset: 0, transform: `translate(${camX}px, ${camY}px) scale(${camScale})`, transformOrigin: "center center" }}>
        {cards.map((c) => {
          const sp = spring({ frame: Math.max(0, frame - c.idx * 5), fps, config: { damping: 16, stiffness: 135 } });
          const isFocus = !overview && c.idx === activeIdx;
          const sweepX = ((frame * 14 + c.idx * 90) % (c.w + 320)) - 160;
          return (
            <div
              key={c.idx}
              style={{
                position: "absolute",
                left: c.cx - c.w / 2,
                top: c.cy - c.h / 2,
                width: c.w,
                height: c.h,
                borderRadius: 16,
                overflow: "hidden",
                backgroundColor: "#0B1120",
                border: isFocus ? `3px solid ${accent}` : "1.5px solid rgba(15, 23, 42, 0.16)",
                boxShadow: isFocus
                  ? "0 30px 70px rgba(37, 99, 235, 0.28), 0 0 0 6px rgba(37, 99, 235, 0.12)"
                  : "0 16px 38px rgba(15, 23, 42, 0.16)",
                transform: `rotate(${isFocus ? 0 : c.tilt}deg) scale(${(0.88 + sp * 0.12) * (isFocus ? 1.04 : 0.97)}) translateY(${(1 - sp) * 28}px)`,
                opacity: sp * (overview || isFocus ? 1 : 0.72),
                zIndex: isFocus ? 8 : 2,
              }}
            >
              {c.url ? (
                <img src={c.url} style={{ width: "100%", height: "100%", objectFit: "contain", backgroundColor: "#0B1120", display: "block" }} />
              ) : (
                <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#E2E8F0", fontSize: 22, fontWeight: 700 }}>
                  {headline || `CARD 0${c.idx + 1}`}
                </div>
              )}
              {/* 卡片编号标签 */}
              <div style={{ position: "absolute", top: 10, left: 10, padding: "3px 9px", borderRadius: 6, backgroundColor: isFocus ? accent : "rgba(15,23,42,0.82)", color: "#FFFFFF", fontSize: 11, fontFamily: FONT_MONO, fontWeight: 800 }}>
                0{c.idx + 1}
              </div>
              {/* 聚焦卡片柔和斜向高光扫掠 */}
              {isFocus && (
                <div
                  style={{
                    position: "absolute",
                    top: -40,
                    left: sweepX,
                    width: 90,
                    height: c.h + 80,
                    background: "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.22) 50%, rgba(255,255,255,0) 100%)",
                    transform: "rotate(18deg)",
                    pointerEvents: "none",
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
