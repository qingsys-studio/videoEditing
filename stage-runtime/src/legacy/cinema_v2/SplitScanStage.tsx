/**
 * SplitScanStage: 双层遮罩扫描合成舞台（现实画面 vs 3D 空间线框/代码透视）
 * 复现标杆 Vibe-Motion 视觉魔法：一条强发光青蓝扫描线横扫真实素材，
 * 一侧保持 100% 锐利原画，另一侧实时剥离为深邃半透明线框、深度坐标(z=1.98m)与底部滚动代码。
 */

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";
import { OpticalCinemaShell, type OpticalShellConfig } from "./OpticalCinemaShell.js";

const DEFAULT_CODE_LINES = [
  "for idx, card in enumerate(scene.cards):",
  "    card.orbit(t, focal_plane, phase=idx * 45°)",
  "    card.render(shadow=True, blur=velocity_blur)",
  "camera.rack_focus(z=1.98m, damping=0.72)",
];

const WIREFRAME_BOXES = [
  { left: "26%", top: "18%", w: "19%", h: "16%", label: "node[01]  z=3.68m", inner: "spring(t, ζ=.72)" },
  { left: "62%", top: "21%", w: "22%", h: "17%", label: "node[02]  z=3.42m", inner: "orbit(r=0.95m)" },
  { left: "18%", top: "44%", w: "28%", h: "24%", label: "mesh[03]  z=1.98m", inner: "depth_mask=True" },
  { left: "66%", top: "46%", w: "24%", h: "22%", label: "hud[04]   z=1.64m", inner: "render(60fps)" },
];

export const SplitScanStage: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;
  const imgs = extractScreenshotUrls(spec);
  const imgUrl = imgs[0] || "";
  const headline = String(p.headline || p.title || "");
  const subline = String(p.subline || p.subtext || "");
  const codeLines = Array.isArray(p.code_lines) && p.code_lines.length > 0 ? p.code_lines.map(String) : DEFAULT_CODE_LINES;
  const rawDepthTags = Array.isArray(p.depth_tags) ? (p.depth_tags as Record<string, unknown>[]) : [];
  const activeBoxes =
    rawDepthTags.length > 0
      ? rawDepthTags.slice(0, 4).map((dt, idx) => ({
          left: `${Math.min(72, Math.max(38, Math.round(Number(dt.x ?? 0.55) * 100)))}%`,
          top: `${Math.min(56, Math.max(16, Math.round(Number(dt.y ?? 0.24 + idx * 0.2) * 100)))}%`,
          w: "24%",
          h: "18%",
          label: `${String(dt.label || `mesh[0${idx + 1}]`)}  z=${String(dt.z || "1.85m")}`,
          inner: codeLines[idx % codeLines.length] || "uv_sync(60fps)",
        }))
      : WIREFRAME_BOXES;
  const optShell = (p.optical_shell || { motion_blur_px: 4, rack_focus: "none", foreground_prop: "code_glass" }) as OpticalShellConfig;

  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  // 扫描线从右侧 82% 快速扫向左侧 36% 切开大半屏代码层，确保右侧代码终端 100% 完整可见绝不裁切
  const scanPct = interpolate(progress, [0, 0.45, 1.0], [82, 36, 40], { extrapolateRight: "clamp" });

  const camScale = interpolate(progress, [0, 1], [1.02, 1.08]);
  const camX = interpolate(progress, [0, 1], [-12, 16]);
  const titleIn = spring({ frame: Math.max(0, frame - 5), fps, config: { damping: 18, stiffness: 85 } });
  const visibleChars = Math.floor(progress * 180);

  return (
    <OpticalCinemaShell config={optShell} velocityX={0.8} velocityY={0}>
      <AbsoluteFill style={{ backgroundColor: "#040812", overflow: "hidden" }}>
        {/* 底层 1：左侧 100% 锐利真实画面（RENDER 层） */}
        <AbsoluteFill style={{ transform: `scale(${camScale.toFixed(4)}) translateX(${camX.toFixed(1)}px)` }}>
          {imgUrl ? (
            <Img src={imgUrl} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          ) : (
            <AbsoluteFill style={{ background: "linear-gradient(135deg, #1e293b, #0f172a)" }} />
          )}
        </AbsoluteFill>

        {/* 顶层 2：扫描线右侧半透明代码/线框解构层（CODE 层） */}
        <AbsoluteFill
          style={{
            clipPath: `inset(0 0 0 ${scanPct.toFixed(2)}%)`,
            background: "rgba(3, 10, 24, 0.78)",
          }}
        >
          {/* 透视暗网格 */}
          <AbsoluteFill
            style={{
              backgroundImage:
                "linear-gradient(rgba(56,189,248,0.14) 1px, transparent 1px), linear-gradient(90deg, rgba(56,189,248,0.14) 1px, transparent 1px)",
              backgroundSize: "48px 48px",
            }}
          />

          {/* 多个带深度坐标的发光线框追踪框 */}
          {activeBoxes.map((b, i) => {
            const drift = Math.sin(frame * 0.08 + i * 1.4) * 6;
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: b.left,
                  top: b.top,
                  width: b.w,
                  height: b.h,
                  transform: `translateY(${drift.toFixed(1)}px)`,
                  border: "2px solid rgba(125, 211, 252, 0.85)",
                  boxShadow: "0 0 18px rgba(56, 189, 248, 0.35), inset 0 0 22px rgba(56, 189, 248, 0.14)",
                  background: "rgba(15, 23, 42, 0.36)",
                }}
              >
                <div
                  style={{
                    position: "absolute",
                    top: -24,
                    left: 0,
                    fontFamily: FONT_MONO,
                    fontSize: 14,
                    color: "#7dd3fc",
                    whiteSpace: "nowrap",
                    textShadow: "0 0 8px rgba(56,189,248,0.8)",
                  }}
                >
                  {b.label}
                </div>
                <div
                  style={{
                    position: "absolute",
                    inset: 0,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontFamily: FONT_MONO,
                    fontSize: 16,
                    color: "#e0f2fe",
                  }}
                >
                  {b.inner}
                </div>
              </div>
            );
          })}

          {/* 右下角代码终端框（严格位于扫描线右侧区域 left: 44%..95%，彻底杜绝左半边文字被 clipPath 裁掉变成黑空框） */}
          <div
            style={{
              position: "absolute",
              left: "44%",
              right: "4.5%",
              bottom: Math.round(height * 0.165),
              padding: "12px 18px",
              borderRadius: 10,
              background: "rgba(2, 6, 23, 0.88)",
              border: "1px solid rgba(56, 189, 248, 0.48)",
              boxShadow: "0 12px 32px rgba(0,0,0,0.65)",
              fontFamily: FONT_MONO,
              fontSize: Math.round(height * 0.02),
              color: "#e2e8f0",
              lineHeight: 1.55,
            }}
          >
            {codeLines.slice(0, 4).map((ln, idx) => {
              const shown = ln.slice(0, Math.max(1, visibleChars - idx * 18));
              return (
                <div key={idx} style={{ color: idx === 0 ? "#38bdf8" : "#a7f3d0", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  <span style={{ color: "#64748b", marginRight: 8 }}>{idx + 1}</span>
                  {shown}
                </div>
              );
            })}
          </div>
        </AbsoluteFill>

        {/* 发光激光扫描分割线 + RENDER / CODE 标识 */}
        <div
          style={{
            position: "absolute",
            left: `${scanPct.toFixed(2)}%`,
            top: 0,
            bottom: 0,
            width: 4,
            marginLeft: -2,
            background: "#e0f2fe",
            boxShadow: "0 0 18px #38bdf8, 0 0 42px #38bdf8, 0 0 80px rgba(56,189,248,0.85)",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: `calc(${scanPct.toFixed(2)}% - 88px)`,
            top: 26,
            fontFamily: FONT_MONO,
            fontSize: 15,
            fontWeight: 800,
            color: "#ffffff",
            textShadow: "0 2px 10px rgba(0,0,0,0.9)",
          }}
        >
          RENDER
        </div>
        <div
          style={{
            position: "absolute",
            left: `calc(${scanPct.toFixed(2)}% + 16px)`,
            top: 26,
            fontFamily: FONT_MONO,
            fontSize: 15,
            fontWeight: 800,
            color: "#38bdf8",
            textShadow: "0 0 12px rgba(56,189,248,0.9)",
          }}
        >
          CODE
        </div>

        {/* 仅当显式开启 ppt_header 时才显示左上角标题，避免叠在白底网页顶栏上产生视觉打架 */}
        {Boolean(p.ppt_header === true) && headline && (
          <div
            style={{
              position: "absolute",
              left: Math.round(width * 0.045),
              top: Math.round(height * 0.075),
              opacity: titleIn,
              transform: `translateY(${interpolate(titleIn, [0, 1], [14, 0])}px)`,
              maxWidth: "46%",
            }}
          >
            <div style={{ fontFamily: FONT_SANS, fontSize: Math.round(height * 0.044), fontWeight: 900, color: "#f8fafc", textShadow: "0 4px 24px rgba(0,0,0,0.85)" }}>
              {headline}
            </div>
            {subline && (
              <div style={{ fontFamily: FONT_SANS, fontSize: Math.round(height * 0.022), color: "#cbd5e1", marginTop: 6, textShadow: "0 2px 14px rgba(0,0,0,0.9)" }}>
                {subline}
              </div>
            )}
          </div>
        )}
      </AbsoluteFill>
    </OpticalCinemaShell>
  );
};
