/**
 * CutTransitionLayer：4 套商业级高频镜间视觉转场（全程确定性纯函数，零 rAF/wall-clock）：
 * - whip_pan: 方向性甩镜推入 + 动感扫光带
 * - mask_wipe: 12° 斜角几何遮罩丝滑擦除 + 锐利高光边界线
 * - impact_flash: 2~3 帧高对比闪白冲击帧 + 瞬态爆点缩放
 * - smooth_zoom_cut: 匹配动势弹性缩放切镜
 */

import React from "react";
import { AbsoluteFill, Easing, interpolate } from "../../bridge/remotion-shim";

export type CutTransitionKind = "none" | "whip_pan" | "mask_wipe" | "impact_flash" | "smooth_zoom_cut";

export interface CutTransitionLayerProps {
  transitionIn?: string;
  localTimeSec: number;
  durationSec?: number;
  accentColor?: string;
  children: React.ReactNode;
}

export const CutTransitionLayer: React.FC<CutTransitionLayerProps> = ({
  transitionIn = "none",
  localTimeSec,
  durationSec = 0.36,
  accentColor = "#38bdf8",
  children,
}) => {
  const kind = String(transitionIn || "none").trim().toLowerCase() as CutTransitionKind;
  if (kind === "none" || localTimeSec >= durationSec) {
    return <AbsoluteFill>{children}</AbsoluteFill>;
  }

  const p = Math.min(1, Math.max(0, localTimeSec / Math.max(0.05, durationSec)));
  const eased = Easing.out(Easing.cubic)(p);

  if (kind === "whip_pan") {
    const tx = interpolate(eased, [0, 1], [18, 0]);
    const streakOpacity = interpolate(p, [0, 0.35, 1], [0.75, 0.45, 0]);
    const streakX = interpolate(eased, [0, 1], [100, -35]);
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <AbsoluteFill style={{ transform: `translateX(${tx}%) scale(${interpolate(eased, [0, 1], [1.06, 1])})` }}>
          {children}
        </AbsoluteFill>
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            opacity: streakOpacity,
            transform: `translateX(${streakX}%)`,
            background: `linear-gradient(90deg, transparent 0%, ${accentColor}55 38%, rgba(255,255,255,0.82) 50%, ${accentColor}55 62%, transparent 100%)`,
          }}
        />
      </AbsoluteFill>
    );
  }

  if (kind === "mask_wipe") {
    const edge = interpolate(eased, [0, 1], [0, 118]);
    const clip = `polygon(0% 0%, ${edge}% 0%, ${Math.max(0, edge - 14)}% 100%, 0% 100%)`;
    const lineLeft = interpolate(eased, [0, 1], [-8, 108]);
    const lineOpacity = interpolate(p, [0, 0.75, 1], [0.95, 0.8, 0]);
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <AbsoluteFill style={{ clipPath: clip }}>{children}</AbsoluteFill>
        <div
          style={{
            position: "absolute",
            top: "-10%",
            bottom: "-10%",
            left: `${lineLeft}%`,
            width: 8,
            transform: "skewX(-12deg)",
            background: `linear-gradient(180deg, ${accentColor}, #ffffff, ${accentColor})`,
            boxShadow: `0 0 28px ${accentColor}`,
            opacity: lineOpacity,
            pointerEvents: "none",
          }}
        />
      </AbsoluteFill>
    );
  }

  if (kind === "impact_flash") {
    // 前 2~3 帧（~0.09s）强闪白冲击 + 快速回落
    const flashOpacity = localTimeSec < 0.08 ? 0.92 : interpolate(p, [0.22, 1], [0.65, 0], { extrapolateLeft: "clamp" });
    const punchScale = interpolate(eased, [0, 0.35, 1], [1.08, 1.02, 1.0]);
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <AbsoluteFill style={{ transform: `scale(${punchScale})` }}>{children}</AbsoluteFill>
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "#ffffff",
            opacity: Math.max(0, flashOpacity),
            pointerEvents: "none",
          }}
        />
      </AbsoluteFill>
    );
  }

  if (kind === "smooth_zoom_cut") {
    const scale = interpolate(eased, [0, 1], [1.14, 1.0]);
    const opacity = interpolate(p, [0, 0.35], [0.25, 1], { extrapolateRight: "clamp" });
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <AbsoluteFill style={{ transform: `scale(${scale})`, opacity }}>{children}</AbsoluteFill>
      </AbsoluteFill>
    );
  }

  return <AbsoluteFill>{children}</AbsoluteFill>;
};
