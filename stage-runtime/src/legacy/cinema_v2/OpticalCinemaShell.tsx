/**
 * OpticalCinemaShell: 电影光学物理包装器
 * 接收 direction_compiler 编译出的 optical_shell 指令，提供：
 * 1. 速度驱动方向性运动模糊（Directional Motion Blur via SVG feGaussianBlur）
 * 2. 可编程景深拉焦（Rack Focus: blur_to_sharp / sharp_to_blur / pull_mid）
 * 3. 前景纵深视差遮挡层（Foreground Parallax: bokeh_edge / desk_silhouette / lens_flare_bar / code_glass）
 */

import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_MONO } from "../paradigms/types.js";

export interface OpticalShellConfig {
  enabled?: boolean;
  shot_size?: string;
  fov?: number;
  scale_bias?: number;
  vignette?: number;
  camera_move?: string;
  motion_blur_px?: number;
  rack_focus?: "none" | "blur_to_sharp" | "sharp_to_blur" | "pull_mid";
  foreground_prop?: "none" | "bokeh_edge" | "desk_silhouette" | "lens_flare_bar" | "code_glass";
}

export interface OpticalCinemaShellProps {
  config?: OpticalShellConfig;
  /** 当前帧摄影机瞬时速度向量（像素/帧），用于驱动真实方向性运动模糊 */
  velocityX?: number;
  velocityY?: number;
  children: React.ReactNode;
}

export const OpticalCinemaShell: React.FC<OpticalCinemaShellProps> = ({
  config,
  velocityX = 0,
  velocityY = 0,
  children,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames, width, height } = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const filterId = `cinema-mblur-${Math.round(width)}-${Math.round(height)}`;

  const maxBlur = Math.max(0, Math.min(20, Number(config?.motion_blur_px ?? 0)));
  const rack = config?.rack_focus || "none";
  const fgProp = config?.foreground_prop || "none";
  const vignette = Number(config?.vignette ?? 0.36);

  // 1. 景深拉焦曲线（仅在镜头首尾 0.16s 极短呼吸拉焦，绝不造成长时间近视眼发糊）
  let rackBlur = 0;
  if (rack === "blur_to_sharp") {
    rackBlur = interpolate(progress, [0, 0.14], [7.0, 0], { extrapolateRight: "clamp" });
  } else if (rack === "sharp_to_blur") {
    rackBlur = interpolate(progress, [0.86, 1.0], [0, 7.0], { extrapolateLeft: "clamp" });
  }

  // 2. 方向性运动模糊（设置速度死区阈值 16px/frame：只有高速甩镜瞬间才触发利落动态模糊，落点定焦 100% 像素级锐利）
  const effVx = Math.max(0, Math.abs(velocityX) - 16);
  const effVy = Math.max(0, Math.abs(velocityY) - 16);
  const blurX = Math.min(maxBlur, effVx * 0.18) + rackBlur;
  const blurY = Math.min(maxBlur, effVy * 0.18) + rackBlur;
  const useFilter = blurX > 0.45 || blurY > 0.45;

  // 3. 前景视差偏移（前景移动速度比主体快 1.8x，制造强烈电影纵深）
  const fgDriftX = interpolate(progress, [0, 1], [65, -85]);
  const fgDriftY = interpolate(progress, [0, 1], [-18, 22]);

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <svg width="0" height="0" style={{ position: "absolute" }}>
        <defs>
          <filter id={filterId} x="-10%" y="-10%" width="120%" height="120%">
            <feGaussianBlur in="SourceGraphic" stdDeviation={`${blurX.toFixed(2)} ${blurY.toFixed(2)}`} />
          </filter>
        </defs>
      </svg>

      <AbsoluteFill style={{ filter: useFilter ? `url(#${filterId})` : "none" }}>{children}</AbsoluteFill>

      {/* 前景纵深遮挡视差层 */}
      {fgProp === "bokeh_edge" && (
        <AbsoluteFill style={{ pointerEvents: "none" }}>
          <div
            style={{
              position: "absolute",
              left: -90 + fgDriftX * 1.1,
              top: height * 0.14 + fgDriftY,
              width: 240,
              height: 240,
              borderRadius: "50%",
              background: "radial-gradient(circle, rgba(56,189,248,0.28) 0%, rgba(56,189,248,0) 70%)",
              filter: "blur(22px)",
            }}
          />
          <div
            style={{
              position: "absolute",
              right: -110 + fgDriftX * 0.8,
              bottom: height * 0.12 - fgDriftY,
              width: 300,
              height: 300,
              borderRadius: "50%",
              background: "radial-gradient(circle, rgba(245,158,11,0.24) 0%, rgba(245,158,11,0) 72%)",
              filter: "blur(26px)",
            }}
          />
        </AbsoluteFill>
      )}

      {fgProp === "desk_silhouette" && (
        <AbsoluteFill style={{ pointerEvents: "none" }}>
          <div
            style={{
              position: "absolute",
              left: -60 + fgDriftX * 1.35,
              bottom: -40,
              width: Math.round(width * 0.17),
              height: Math.round(height * 0.52),
              borderRadius: 28,
              background: "linear-gradient(160deg, rgba(15,23,42,0.88), rgba(2,6,23,0.96))",
              border: "1px solid rgba(148,163,184,0.18)",
              transform: "rotate(-6deg)",
              filter: "blur(5px)",
              boxShadow: "24px 0 48px rgba(0,0,0,0.65)",
            }}
          />
        </AbsoluteFill>
      )}

      {fgProp === "lens_flare_bar" && (
        <AbsoluteFill style={{ pointerEvents: "none" }}>
          <div
            style={{
              position: "absolute",
              left: 0,
              top: height * (0.28 + progress * 0.12),
              width: "100%",
              height: 4,
              background: "linear-gradient(90deg, transparent 5%, rgba(56,189,248,0.55) 45%, rgba(255,255,255,0.85) 52%, rgba(168,85,247,0.45) 62%, transparent 95%)",
              filter: "blur(4px)",
              opacity: 0.65,
            }}
          />
        </AbsoluteFill>
      )}

      {fgProp === "code_glass" && (
        <AbsoluteFill style={{ pointerEvents: "none" }}>
          <div
            style={{
              position: "absolute",
              right: 28 + fgDriftX * 0.5,
              top: Math.round(height * 0.08),
              padding: "10px 14px",
              borderRadius: 10,
              background: "rgba(2, 6, 23, 0.52)",
              border: "1px solid rgba(56, 189, 248, 0.28)",
              fontFamily: FONT_MONO,
              fontSize: 12,
              color: "rgba(125, 211, 252, 0.85)",
              lineHeight: 1.5,
              filter: "blur(0.6px)",
            }}
          >
            <div>CAM // FOV {config?.fov ?? 45}mm</div>
            <div>MBLUR // {blurX.toFixed(1)}px</div>
            <div>FOCUS // {rack}</div>
          </div>
        </AbsoluteFill>
      )}

      {/* 克制电影暗角 */}
      {vignette > 0.05 && (
        <AbsoluteFill
          style={{
            pointerEvents: "none",
            background: `radial-gradient(ellipse at center, transparent 58%, rgba(2,6,23,${Math.min(0.75, vignette)}) 100%)`,
          }}
        />
      )}
    </AbsoluteFill>
  );
};
