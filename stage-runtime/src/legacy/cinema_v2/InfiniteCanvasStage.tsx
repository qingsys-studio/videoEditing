/**
 * InfiniteCanvasStage: 连续无限画布 · 摄影机高速俯冲穿梭舞台（彻底消灭 PPT 翻页感）
 * - 把 3~6 张素材、手写数学公式/架构连线错落铺在同一张 4200x2400 超大 2.5D 桌面上；
 * - 摄影机沿平滑航点带着俯仰透视与速度驱动方向性运动模糊（Motion Blur）连续滑行掠过，
 *   每一帧画面都保留空间连贯性与半截前后景卡片。
 */

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, FONT_SERIF, type ParadigmSceneProps } from "../paradigms/types.js";
import { OpticalCinemaShell, type OpticalShellConfig } from "./OpticalCinemaShell.js";

interface CanvasCardLayout {
  x: number;
  y: number;
  w: number;
  h: number;
  rot: number;
  z: number;
  tag: string;
}

const DEFAULT_CARDS: CanvasCardLayout[] = [
  { x: 680, y: 540, w: 720, h: 460, rot: -4.2, z: 20, tag: "01 // ORIGIN" },
  { x: 1580, y: 740, w: 760, h: 480, rot: 3.1, z: 45, tag: "02 // CORE" },
  { x: 2440, y: 490, w: 740, h: 470, rot: -2.6, z: 30, tag: "03 // MOTION" },
  { x: 3260, y: 820, w: 780, h: 490, rot: 2.2, z: 55, tag: "04 // RESOLVE" },
  { x: 1120, y: 1260, w: 680, h: 430, rot: -3.5, z: 15, tag: "05 // DETAIL" },
];

const FORMULA_DECOR = [
  { x: 380, y: 260, text: "x(t) = Σ w_i · B_i(t)   ∂L/∂θ → 0" },
  { x: 1240, y: 310, text: "spring(ζ=0.72, ω=14.5) · v(t)" },
  { x: 2150, y: 230, text: "P(y | x) = exp(s_y) / Σ exp(s_j)" },
  { x: 2920, y: 310, text: "M_cam = LookAt(pos(t), target(t))" },
  { x: 820, y: 1120, text: "∇ × F(x, y, z) = curlNoise(p · 0.32)" },
  { x: 2040, y: 1180, text: "Δt_cut = -0.30s  // J-Cut Audio Lead" },
  { x: 3050, y: 1380, text: "F_blur = k · ||dP/dt|| · dir" },
];

export const InfiniteCanvasStage: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;
  const imgs = extractScreenshotUrls(spec);
  const headline = String(p.headline || p.title || "");
  const subline = String(p.subline || p.subtext || "");
  const theme = String(p.canvas_theme || "paper_formula").toLowerCase();
  const optShell = (p.optical_shell || { motion_blur_px: 11, rack_focus: "blur_to_sharp", foreground_prop: "bokeh_edge" }) as OpticalShellConfig;

  const isDark = theme === "blueprint_dark" || theme === "film_desk";
  const bgStyle =
    theme === "blueprint_dark"
      ? "radial-gradient(circle at 40% 35%, #0f2942 0%, #071320 75%)"
      : theme === "film_desk"
        ? "radial-gradient(circle at 50% 40%, #1c1917 0%, #09090b 80%)"
        : "radial-gradient(circle at 45% 40%, #faf8f4 0%, #ebe5d8 85%)";

  const cards = DEFAULT_CARDS.slice(0, Math.max(3, Math.min(5, imgs.length || 4)));
  const rawCallouts = Array.isArray(p.callouts) ? (p.callouts as Record<string, unknown>[]) : [];

  // 计算连续摄影机航点（落点留足 55% 清晰停留阅读窗口，转场段 45% 极速甩镜飞跃）
  const evalCameraAt = (f: number) => {
    const segCount = Math.max(1, cards.length - 1);
    const totalProg = Math.min(1, Math.max(0, f / Math.max(1, durationInFrames - 1)));
    const scaled = totalProg * segCount;
    const segIdx = Math.min(segCount - 1, Math.floor(scaled));
    const rawT = scaled - segIdx;
    // 前 28% 与后 27% 稳稳锁定在卡片上清晰展示，仅中间 45% 区间高速甩镜飞向下一张
    const moveT = Math.min(1, Math.max(0, (rawT - 0.28) / 0.44));
    const smooth = moveT < 0.5 ? 4 * moveT * moveT * moveT : 1 - Math.pow(-2 * moveT + 2, 3) / 2;

    const a = cards[segIdx];
    const b = cards[Math.min(cards.length - 1, segIdx + 1)];
    const cx = a.x + a.w * 0.5 + (b.x + b.w * 0.5 - (a.x + a.w * 0.5)) * smooth;
    const cy = a.y + a.h * 0.5 + (b.y + b.h * 0.5 - (a.y + a.h * 0.5)) * smooth;
    const zoom = interpolate(Math.sin(moveT * Math.PI), [0, 1], [1.16, 0.88]);
    const tiltZ = interpolate(smooth, [0, 1], [-a.rot * 0.45, -b.rot * 0.45]);
    const tiltX = interpolate(Math.sin(moveT * Math.PI), [0, 1], [5, 14]);
    return { cx, cy, zoom, tiltZ, tiltX };
  };

  const cur = evalCameraAt(frame);
  const prev = evalCameraAt(Math.max(0, frame - 1));
  const velX = (cur.cx - prev.cx) * 1.15;
  const velY = (cur.cy - prev.cy) * 1.15;

  const titleIn = spring({ frame: Math.max(0, frame - 4), fps, config: { damping: 18, stiffness: 90 } });
  const tx = width * 0.5 - cur.cx;
  const ty = height * 0.5 - cur.cy;

  return (
    <AbsoluteFill>
      <OpticalCinemaShell config={optShell} velocityX={velX} velocityY={velY}>
        <AbsoluteFill style={{ background: bgStyle, perspective: 1400, overflow: "hidden" }}>
        {/* 4200x2400 连续 2.5D 大桌面 */}
        <div
          style={{
            position: "absolute",
            width: 4400,
            height: 2200,
            transformOrigin: `${cur.cx}px ${cur.cy}px`,
            transform: `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${cur.zoom.toFixed(4)}) rotateX(${cur.tiltX.toFixed(2)}deg) rotateZ(${cur.tiltZ.toFixed(2)}deg)`,
            transformStyle: "preserve-3d",
            backgroundImage: isDark
              ? "linear-gradient(rgba(56,189,248,0.09) 1px, transparent 1px), linear-gradient(90deg, rgba(56,189,248,0.09) 1px, transparent 1px)"
              : "linear-gradient(rgba(15,23,42,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(15,23,42,0.06) 1px, transparent 1px)",
            backgroundSize: "64px 64px",
          }}
        >
          {/* 手写数学公式与手稿批注层 */}
          {FORMULA_DECOR.map((item, i) => (
            <div
              key={i}
              style={{
                position: "absolute",
                left: item.x,
                top: item.y,
                fontFamily: FONT_SERIF,
                fontStyle: "italic",
                fontSize: 38,
                letterSpacing: "0.04em",
                color: isDark ? "rgba(148, 163, 184, 0.22)" : "rgba(30, 41, 59, 0.16)",
                userSelect: "none",
                whiteSpace: "nowrap",
              }}
            >
              {item.text}
            </div>
          ))}

          {/* 卡片间的手绘矢量导引曲线 */}
          <svg width="4400" height="2200" style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
            {cards.slice(0, -1).map((c, idx) => {
              const n = cards[idx + 1];
              const x1 = c.x + c.w * 0.5;
              const y1 = c.y + c.h * 0.5;
              const x2 = n.x + n.w * 0.5;
              const y2 = n.y + n.h * 0.5;
              const mx = (x1 + x2) * 0.5;
              const my = Math.min(y1, y2) - 140;
              return (
                <path
                  key={idx}
                  d={`M ${x1} ${y1} Q ${mx} ${my} ${x2} ${y2}`}
                  fill="none"
                  stroke={isDark ? "rgba(56,189,248,0.45)" : "rgba(234,88,12,0.42)"}
                  strokeWidth="4"
                  strokeDasharray="14 10"
                />
              );
            })}
          </svg>

          {/* 错落铺排在连续桌面上的高清素材卡片（真实绑定导演 callouts 中文业务标签） */}
          {cards.map((c, idx) => {
            const imgUrl = imgs.length > 0 ? imgs[idx % imgs.length] : "";
            const co = rawCallouts[idx] || {};
            const tagLabel = co.label ? `0${idx + 1} · ${String(co.label)}` : `STAGE 0${idx + 1}`;
            const tagDetail = co.detail ? String(co.detail) : "";
            return (
              <div
                key={idx}
                style={{
                  position: "absolute",
                  left: c.x,
                  top: c.y,
                  width: c.w,
                  height: c.h,
                  transform: `rotate(${c.rot}deg) translateZ(${c.z}px)`,
                  borderRadius: 18,
                  overflow: "hidden",
                  background: isDark ? "#0f172a" : "#ffffff",
                  border: isDark ? "2px solid rgba(56,189,248,0.38)" : "3px solid rgba(15,23,42,0.12)",
                  boxShadow: isDark
                    ? "0 34px 70px rgba(0,0,0,0.68), 0 0 28px rgba(56,189,248,0.15)"
                    : "0 28px 60px rgba(15,23,42,0.22), 0 6px 18px rgba(15,23,42,0.12)",
                }}
              >
                {imgUrl ? (
                  <Img src={imgUrl} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                ) : (
                  <div
                    style={{
                      width: "100%",
                      height: "100%",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontFamily: FONT_MONO,
                      fontSize: 28,
                      color: isDark ? "#38bdf8" : "#334155",
                    }}
                  >
                    {c.tag}
                  </div>
                )}
                <div
                  style={{
                    position: "absolute",
                    left: 16,
                    top: 14,
                    padding: "4px 12px",
                    borderRadius: 6,
                    background: isDark ? "rgba(2,6,23,0.78)" : "rgba(15,23,42,0.82)",
                    color: "#f8fafc",
                    fontFamily: FONT_SANS,
                    fontSize: 16,
                    fontWeight: 800,
                  }}
                >
                  {tagLabel}
                  {tagDetail ? <span style={{ fontWeight: 500, opacity: 0.82, marginLeft: 8 }}>{tagDetail}</span> : null}
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
      </OpticalCinemaShell>

      {/* 左上角独立锐利浮标（位于光学模糊层外部，永远 100% 清晰可读） */}
      {headline && (
        <div
          style={{
            position: "absolute",
            left: Math.round(width * 0.045),
            top: Math.round(height * 0.055),
            opacity: titleIn,
            transform: `translateY(${interpolate(titleIn, [0, 1], [16, 0])}px)`,
            padding: "10px 18px",
            borderRadius: 12,
            background: isDark ? "rgba(2, 6, 23, 0.76)" : "rgba(255, 255, 255, 0.9)",
            border: isDark ? "1px solid rgba(56,189,248,0.34)" : "1px solid rgba(15,23,42,0.14)",
            boxShadow: "0 12px 32px rgba(0,0,0,0.16)",
            maxWidth: "52%",
            pointerEvents: "none",
          }}
        >
          <div style={{ fontFamily: FONT_SANS, fontSize: Math.round(height * 0.036), fontWeight: 900, color: isDark ? "#f8fafc" : "#0f172a" }}>
            {headline}
          </div>
          {subline && (
            <div style={{ fontFamily: FONT_SANS, fontSize: Math.round(height * 0.019), color: isDark ? "#94a3b8" : "#475569", marginTop: 4 }}>
              {subline}
            </div>
          )}
        </div>
      )}
    </AbsoluteFill>
  );
};
