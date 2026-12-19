/**
 * 范式 C：高清保真 UI 展示（crisp_ui · 动态深空氛围 + 真 2x 清晰局部放大镜升级版）。
 * 原图本体 100% 像素级锐利，背景叠加动态双色流光与漂浮散景，焦点处弹出真 2.0x 清晰放大镜窗 + 光标点击波纹。
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BackdropFX2D } from "./BackdropFX2D.js";
import { FONT_MONO, FONT_SANS, extractScreenshotUrls, type ParadigmSceneProps } from "./types.js";

export const CrispUiShowcase2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const imgs = extractScreenshotUrls(spec);
  const mainImg = imgs[0] || "";
  const headline = String(props.headline || props.title || "");
  const subtext = String(props.subtext || "");
  const accent = String(props.accent_color || spec.fx_preset?.palette?.accent || "#38BDF8");
  const isLight =
    String(props.board_theme || "").toLowerCase().includes("light") ||
    String(props.surface_tone || "").toLowerCase() === "light_white";
  const showPptHeader = Boolean(props.ppt_header === true);

  const focusX = Math.max(0.18, Math.min(0.82, Number(props.focus_x ?? 0.54)));
  const focusY = Math.max(0.18, Math.min(0.82, Number(props.focus_y ?? 0.45)));
  const safeBottom = spec.reserve_subtitle_zone ? Math.round(height * 0.2) : Math.round(height * 0.06);

  const enter = spring({ frame, fps, config: { damping: 18, stiffness: 115 } });
  const prog = frame / Math.max(1, durationInFrames - 1);
  const subtleScale = interpolate(prog, [0, 1], [1.0, 1.03]);

  const lensStart = Math.round(durationInFrames * 0.24);
  const lensEnter = spring({ frame: Math.max(0, frame - lensStart), fps, config: { damping: 15, stiffness: 145 } });
  const lensExit = interpolate(prog, [0.86, 0.96], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const lensOpacity = mainImg ? Math.min(lensEnter, lensExit) : 0;

  const frameW = Math.round(width * 0.89);
  const frameH = Math.round(height - safeBottom - (showPptHeader && headline ? 126 : 56));
  const frameLeft = Math.round((width - frameW) / 2);
  const frameTop = showPptHeader && headline ? 92 : 28;

  // 真 2x 放大镜窗口尺寸与位置
  const magW = Math.round(Math.min(frameW * 0.34, 460));
  const magH = Math.round(magW * 0.62);
  const targetX = frameLeft + Math.round(frameW * focusX);
  const targetY = frameTop + Math.round(frameH * focusY);
  const rippleProg = ((Math.max(0, frame - lensStart) % Math.max(18, fps)) / Math.max(18, fps));

  return (
    <AbsoluteFill style={{ fontFamily: FONT_SANS, overflow: "hidden" }}>
      <BackdropFX2D variant={isLight ? "editorial_paper_fx" : "studio_dark_fx"} accent={accent} secondary="#818CF8" />

      {/* 仅当显式开启 ppt_header 时才渲染顶部栏目标题（电影/Vibe 默认去 PPT 页眉） */}
      {showPptHeader && headline && (
        <div style={{ position: "absolute", top: 24, left: frameLeft, right: frameLeft, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div style={{ width: 6, height: 32, borderRadius: 3, backgroundColor: accent }} />
            <div style={{ fontSize: Math.round(Math.min(width, height) * 0.038), fontWeight: 900, color: isLight ? "#0F172A" : "#F8FAFC" }}>
              {headline}
            </div>
          </div>
          {subtext && (
            <div style={{ padding: "4px 12px", borderRadius: 999, backgroundColor: "rgba(56,189,248,0.14)", border: "1px solid rgba(56,189,248,0.35)", fontSize: 12, fontFamily: FONT_MONO, color: accent, fontWeight: 700 }}>
              {subtext.slice(0, 38)}
            </div>
          )}
        </div>
      )}

      {/* 像素级锐利原图容器 + 动态外圈氛围投影 */}
      <div
        style={{
          position: "absolute",
          left: frameLeft,
          top: frameTop,
          width: frameW,
          height: frameH,
          borderRadius: 16,
          overflow: "hidden",
          border: isLight ? "1px solid rgba(15,23,42,0.08)" : "2px solid rgba(56,189,248,0.28)",
          boxShadow: isLight
            ? "0 28px 70px rgba(15, 23, 42, 0.14)"
            : "0 28px 72px rgba(0, 0, 0, 0.58), 0 0 32px rgba(56, 189, 248, 0.14)",
          backgroundColor: isLight ? "#FFFFFF" : "#0B1120",
          transform: `scale(${(0.95 + enter * 0.05) * subtleScale}) translateY(${(1 - enter) * 18}px)`,
          opacity: enter,
        }}
      >
        {mainImg ? (
          <img src={mainImg} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }} />
        ) : (
          <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#94A3B8", fontSize: 22 }}>
            {headline || "CRISP UI SHOWCASE"}
          </div>
        )}
      </div>

      {/* 点击脉冲波纹 + 真 2.0x 清晰局部放大镜窗 */}
      {lensOpacity > 0.02 && (
        <>
          <div
            style={{
              position: "absolute",
              left: targetX - 24,
              top: targetY - 24,
              width: 48,
              height: 48,
              borderRadius: "50%",
              border: `3px solid ${accent}`,
              transform: `scale(${0.6 + rippleProg * 1.6})`,
              opacity: (1 - rippleProg) * lensOpacity,
              pointerEvents: "none",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: Math.min(width - magW - 28, Math.max(28, targetX - magW / 2)),
              top: Math.min(frameTop + frameH - magH - 12, Math.max(frameTop + 12, targetY - magH / 2)),
              width: magW,
              height: magH,
              borderRadius: 14,
              overflow: "hidden",
              border: `3px solid ${accent}`,
              boxShadow: "0 24px 56px rgba(0,0,0,0.68), 0 0 0 5px rgba(56,189,248,0.22)",
              backgroundColor: "#0B1120",
              opacity: lensOpacity,
              transform: `scale(${0.84 + lensOpacity * 0.16})`,
              pointerEvents: "none",
            }}
          >
            <img
              src={mainImg}
              style={{
                width: `${frameW}px`,
                height: `${frameH}px`,
                objectFit: "contain",
                transform: `translate(${magW / 2 - frameW * focusX}px, ${magH / 2 - frameH * focusY}px) scale(1.75)`,
                transformOrigin: `${frameW * focusX}px ${frameH * focusY}px`,
              }}
            />
            <div style={{ position: "absolute", top: 8, left: 8, padding: "2px 10px", borderRadius: 6, backgroundColor: accent, color: "#06111F", fontSize: 11, fontFamily: FONT_MONO, fontWeight: 900 }}>
              ZOOM 1.75× · HD
            </div>
          </div>
        </>
      )}
    </AbsoluteFill>
  );
};
