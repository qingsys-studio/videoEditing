/**
 * 2D 动效字幕叠层组件（SubtitleOverlay2D）：
 * 支持 10 套内置视觉花样 + 任意自定义导入字幕样式 + 自由字号 font_size + 8 种动态特效。
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_MONO, FONT_SANS, FONT_SERIF } from "../paradigms/types.js";
import type { ShotSpecInput } from "../types.js";

export interface SubtitleWordCue {
  text: string;
  start: number;
  end: number;
}

export interface ShotSubtitleCue {
  text: string;
  start: number;
  end: number;
  words?: SubtitleWordCue[];
}

interface SubtitleStylePayload {
  font_family?: string;
  font_size?: number;
  font_weight?: number;
  text_color?: string;
  accent_color?: string;
  stroke_color?: string;
  stroke_width?: number;
  bg_color?: string;
  border_radius?: number;
  position?: string;
  effect?: string;
}

interface SubtitleOverlayConfig {
  enabled?: boolean;
  style_id?: string;
  font_size?: number;
  effect?: string;
  style_spec?: SubtitleStylePayload;
  cues?: ShotSubtitleCue[];
}

function buildOutlineShadow(strokeColor: string, strokeWidth: number): string {
  if (!strokeColor || strokeColor === "transparent" || strokeWidth <= 0) {
    return "0 4px 16px rgba(0,0,0,0.65)";
  }
  const w = Math.max(1, Math.min(5, Math.round(strokeWidth)));
  return `${-w}px ${-w}px 0 ${strokeColor}, ${w}px ${-w}px 0 ${strokeColor}, ${-w}px ${w}px 0 ${strokeColor}, ${w}px ${w}px 0 ${strokeColor}, 0 6px 20px rgba(0,0,0,0.72)`;
}

export const SubtitleOverlay2D: React.FC<{ spec: ShotSpecInput }> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const subCfg = (spec as unknown as { subtitle_overlay?: SubtitleOverlayConfig }).subtitle_overlay;
  if (!subCfg || !subCfg.enabled || !Array.isArray(subCfg.cues) || subCfg.cues.length === 0) {
    return null;
  }

  const nowSec = frame / Math.max(1, fps);
  const activeCue = subCfg.cues.find((c) => nowSec >= c.start - 0.04 && nowSec <= c.end + 0.08);
  if (!activeCue || !activeCue.text.trim()) {
    return null;
  }

  const styleId = String(subCfg.style_id || "modern_outline").toLowerCase();
  const sp = subCfg.style_spec || {};
  const effect = String(subCfg.effect || sp.effect || "spring_pop").toLowerCase();
  const cueStartFrame = Math.max(0, Math.round(activeCue.start * fps));
  const localFrame = Math.max(0, frame - cueStartFrame);
  const pop = spring({ frame: localFrame, fps, config: { damping: 14, stiffness: 180, mass: 0.7 } });

  // 按 1080p 短边基准等比缩放用户设置的字号
  const reqFontSize = Number(subCfg.font_size || sp.font_size || 48);
  const fontSize = Math.max(22, Math.round(reqFontSize * (Math.min(width, height) / 1080)));
  const pos = String(sp.position || "bottom").toLowerCase();
  const justifyMap: Record<string, string> = { top: "flex-start", center: "center", lower_third: "flex-end", bottom: "flex-end" };
  const padEdge = Math.round(height * (pos === "lower_third" ? 0.14 : 0.072));

  const rawFont = String(sp.font_family || "").toLowerCase();
  const fontFamily =
    rawFont.includes("serif") || styleId.includes("serif")
      ? FONT_SERIF
      : rawFont.includes("consolas") || rawFont.includes("mono") || styleId.includes("typewriter")
        ? FONT_MONO
        : FONT_SANS;

  const textColor = String(sp.text_color || "#FFFFFF");
  const accentColor = String(sp.accent_color || "#38BDF8");
  const strokeColor = String(sp.stroke_color || "#090D16");
  const strokeWidth = Number(sp.stroke_width ?? 3);
  const bgColor = String(sp.bg_color || "transparent");
  const borderRadius = Number(sp.border_radius ?? 0);
  const fontWeight = Number(sp.font_weight ?? 800);
  const baseShadow = buildOutlineShadow(strokeColor, strokeWidth);

  const chars = Array.from(activeCue.text.trim());
  const words: SubtitleWordCue[] =
    Array.isArray(activeCue.words) && activeCue.words.length > 0
      ? activeCue.words
      : (() => {
          const span = Math.max(0.2, activeCue.end - activeCue.start);
          return chars.map((ch, idx) => ({
            text: ch,
            start: activeCue.start + (span * idx) / Math.max(1, chars.length),
            end: activeCue.start + (span * (idx + 1)) / Math.max(1, chars.length),
          }));
        })();

  const boxStyle: React.CSSProperties =
    bgColor && bgColor !== "transparent"
      ? {
          background: bgColor,
          border: styleId === "comic_impact" ? `4px solid ${accentColor}` : "1px solid rgba(148, 163, 184, 0.28)",
          borderRadius: borderRadius || 12,
          padding: "10px 24px",
          boxShadow: styleId === "comic_impact" ? "6px 6px 0px #00F5D4" : "0 12px 32px rgba(0, 0, 0, 0.42)",
        }
      : {};

  const textStyle: React.CSSProperties = {
    fontFamily,
    fontSize,
    fontWeight,
    lineHeight: 1.35,
    textAlign: "center",
    color: textColor,
    maxWidth: Math.round(width * 0.86),
    textShadow: baseShadow,
    letterSpacing: styleId.includes("serif") ? 2 : 0.4,
    fontStyle: styleId === "comic_impact" ? "italic" : "normal",
  };

  let content: React.ReactNode = activeCue.text;

  // 8 种字幕动态特效
  if (effect === "word_karaoke") {
    content = (
      <span style={{ display: "inline-flex", flexWrap: "wrap", justifyContent: "center", gap: "1px 2px" }}>
        {words.map((w, i) => {
          const isActive = nowSec >= w.start && nowSec <= w.end + 0.06;
          return (
            <span
              key={i}
              style={{
                display: "inline-block",
                color: isActive ? accentColor : textColor,
                transform: isActive ? "scale(1.18) translateY(-4px)" : "scale(1)",
                textShadow: baseShadow,
              }}
            >
              {w.text}
            </span>
          );
        })}
      </span>
    );
  } else if (effect === "typewriter") {
    const span = Math.max(0.25, (activeCue.end - activeCue.start) * 0.72);
    const prog = Math.min(1, Math.max(0, (nowSec - activeCue.start) / span));
    const shown = Math.max(1, Math.round(prog * chars.length));
    const blink = Math.floor(frame / 6) % 2 === 0;
    content = (
      <span>
        {chars.slice(0, shown).join("")}
        <span style={{ color: accentColor, opacity: blink ? 1 : 0 }}>▍</span>
      </span>
    );
  } else if (effect === "wave_bounce") {
    content = (
      <span style={{ display: "inline-flex", flexWrap: "wrap", justifyContent: "center" }}>
        {chars.map((ch, i) => {
          const waveY = Math.sin(localFrame * 0.28 - i * 0.55) * 6 * pop;
          return (
            <span key={i} style={{ display: "inline-block", transform: `translateY(${waveY.toFixed(1)}px)` }}>
              {ch}
            </span>
          );
        })}
      </span>
    );
  } else if (effect === "neon_pulse") {
    const pulse = 0.75 + 0.25 * Math.sin(frame * 0.24);
    textStyle.textShadow = `0 0 ${Math.round(12 * pulse)}px ${accentColor}, 0 0 ${Math.round(28 * pulse)}px ${accentColor}, ${baseShadow}`;
    boxStyle.opacity = pop;
  } else if (effect === "glitch_rgb") {
    const jitter = localFrame < 9 ? (localFrame % 2 === 0 ? 5 : -4) : 0;
    textStyle.textShadow = `${jitter}px 0 0 rgba(255,46,99,0.9), ${-jitter}px 0 0 rgba(0,245,212,0.9), ${baseShadow}`;
    boxStyle.transform = `translateX(${jitter * 0.6}px)`;
  } else if (effect === "comic_slam") {
    const squashX = interpolate(pop, [0, 0.7, 1], [1.22, 0.95, 1]);
    boxStyle.transform = `rotate(-1.5deg) scale(${squashX}, ${0.88 + pop * 0.12})`;
  } else if (effect === "fade_blur") {
    const blurPx = interpolate(localFrame, [0, 10], [8, 0], { extrapolateRight: "clamp" });
    const alpha = interpolate(localFrame, [0, 10], [0, 1], { extrapolateRight: "clamp" });
    boxStyle.filter = `blur(${blurPx.toFixed(1)}px)`;
    boxStyle.opacity = alpha;
  } else {
    // spring_pop
    boxStyle.transform = `translateY(${(1 - pop) * 14}px) scale(${0.94 + pop * 0.06})`;
    boxStyle.opacity = pop;
  }

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        justifyContent: justifyMap[pos] || "flex-end",
        alignItems: "center",
        paddingBottom: pos === "top" || pos === "center" ? 0 : padEdge,
        paddingTop: pos === "top" ? padEdge : 0,
      }}
    >
      <div style={boxStyle}>
        <div style={textStyle}>{content}</div>
      </div>
    </AbsoluteFill>
  );
};
