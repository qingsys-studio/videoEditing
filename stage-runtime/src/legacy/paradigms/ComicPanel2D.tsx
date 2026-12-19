/**
 * 范式 D：真 2D 二次元漫画分格动力学（comic_panel · 高张力视觉特效升级版）。
 * 接入 BackdropFX2D (comic_burst_fx) 强集中速度线 + 闪烁漫画星芒 + 撞色斜切冲击条 + 弹跳拟声词。
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BackdropFX2D } from "./BackdropFX2D.js";
import { FONT_SANS, extractScreenshotUrls, type ParadigmSceneProps } from "./types.js";

export const ComicPanel2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const imgs = extractScreenshotUrls(spec);
  const headline = String(props.headline || props.title || "高能切入！");
  const comicSfx = String(props.comic_sfx || "BANG!");
  const accent = String(props.accent_color || "#FF2E63");
  const secondary = String(props.secondary_color || "#00F5D4");
  const themeStr = String(props.color_theme || "").toLowerCase();
  const isCyberComic = themeStr.includes("cyber") || themeStr.includes("neon") || themeStr.includes("dark");
  const safeBottom = spec.reserve_subtitle_zone ? Math.round(height * 0.2) : Math.round(height * 0.06);

  const isImpactFrame = frame === 1 || frame === 2;
  const slam = spring({ frame, fps, config: { damping: 10, stiffness: 230, mass: 0.65 } });
  const squashX = interpolate(slam, [0, 0.7, 1], [1.24, 0.94, 1.0]);
  const squashY = interpolate(slam, [0, 0.7, 1], [0.76, 1.06, 1.0]);
  const usableH = height - safeBottom - 54;
  const panelEnter2 = spring({ frame: Math.max(0, frame - 6), fps, config: { damping: 11, stiffness: 210 } });
  const prog = frame / Math.max(1, durationInFrames - 1);

  return (
    <AbsoluteFill style={{ backgroundColor: isImpactFrame ? "#0B0B0F" : (isCyberComic ? "#090418" : "#FFFBEB"), fontFamily: FONT_SANS, overflow: "hidden" }}>
      {!isImpactFrame && <BackdropFX2D variant={isCyberComic ? "cyber_comic_fx" : "comic_burst_fx"} accent={accent} secondary={secondary} />}

      {/* 动态斜切撞色能量装饰条 */}
      <div style={{ position: "absolute", top: 14, left: -60, width: width + 120, height: 18, backgroundColor: accent, transform: "rotate(-1.2deg)", borderBottom: "4px solid #0B0B0F" }} />

      {/* 漫画双格/主格分镜（粗黑硬边 + 撞色硬阴影） */}
      <div
        style={{
          position: "absolute",
          top: 42,
          left: 42,
          right: 42,
          height: usableH,
          display: "grid",
          gridTemplateColumns: imgs.length >= 2 ? "1.35fr 1fr" : "1fr",
          gap: 20,
          transform: `scale(${squashX}, ${squashY})`,
        }}
      >
        <div
          style={{
            position: "relative",
            backgroundColor: "#0F172A",
            border: "7px solid #0B0B0F",
            boxShadow: `12px 12px 0px ${accent}`,
            overflow: "hidden",
            transform: "skewX(-2deg)",
          }}
        >
          {imgs[0] ? (
            <img src={imgs[0]} style={{ width: "100%", height: "100%", objectFit: "contain", backgroundColor: "#0F172A", transform: "skewX(2deg) scale(1.03)" }} />
          ) : (
            <div style={{ width: "100%", height: "100%", background: `linear-gradient(135deg, ${accent}, #111827)` }} />
          )}
          <div
            style={{
              position: "absolute",
              top: 16,
              left: 18,
              backgroundColor: secondary,
              color: "#0B0B0F",
              border: "4px solid #0B0B0F",
              padding: "5px 16px",
              fontSize: 26,
              fontWeight: 900,
              fontStyle: "italic",
              boxShadow: "6px 6px 0px #0B0B0F",
              transform: `rotate(-5deg) scale(${0.95 + Math.sin(prog * Math.PI * 5) * 0.07})`,
            }}
          >
            {comicSfx}
          </div>
        </div>

        {imgs.length >= 2 && (
          <div
            style={{
              position: "relative",
              backgroundColor: "#0F172A",
              border: "7px solid #0B0B0F",
              boxShadow: `12px 12px 0px ${secondary}`,
              overflow: "hidden",
              transform: `skewX(-2deg) translateX(${(1 - panelEnter2) * 84}px)`,
              opacity: panelEnter2,
            }}
          >
            <img src={imgs[1]} style={{ width: "100%", height: "100%", objectFit: "contain", backgroundColor: "#0F172A", transform: "skewX(2deg) scale(1.03)" }} />
            <div
              style={{
                position: "absolute",
                bottom: 14,
                right: 16,
                backgroundColor: "#FACC15",
                color: "#0B0B0F",
                border: "3px solid #0B0B0F",
                padding: "3px 12px",
                fontSize: 16,
                fontWeight: 900,
                fontStyle: "italic",
                boxShadow: "4px 4px 0px #0B0B0F",
              }}
            >
              NEXT ▶
            </div>
          </div>
        )}
      </div>

      {/* 漫画大字冲击横幅 */}
      <div style={{ position: "absolute", bottom: safeBottom + 18, left: 52, right: 52, display: "flex", justifyContent: "center" }}>
        <div
          style={{
            backgroundColor: "#0B0B0F",
            color: "#FFFFFF",
            border: `4px solid ${accent}`,
            boxShadow: `8px 8px 0px ${accent}`,
            padding: "10px 28px",
            fontSize: Math.round(Math.min(width, height) * 0.045),
            fontWeight: 900,
            fontStyle: "italic",
            letterSpacing: 1,
            transform: `rotate(-1.5deg) scale(${slam})`,
          }}
        >
          {headline}
        </div>
      </div>
    </AbsoluteFill>
  );
};
