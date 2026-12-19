/**
 * 物理摄影机包装器（CameraRig）。
 * 100% 基于 Remotion spring() 与确定性谐波微晃实现 5 种连续空间运镜原语，
 * 严禁使用 linear 匀速插值。
 */

import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { CameraRigType } from "../types.js";

export interface CameraRigProps {
  rig?: CameraRigType | string;
  focusX?: number;
  focusY?: number;
  children: React.ReactNode;
}

export const CameraRig: React.FC<CameraRigProps> = ({
  rig = "spring_dolly_in",
  focusX = 0.52,
  focusY = 0.48,
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();

  // 确定性低幅度自然呼吸微晃（模拟真实摄影机稳定器，非随机，保证帧精确复现）
  const t = frame / Math.max(1, fps);
  const breatheX = Math.sin(t * 1.45) * 3.5 + Math.cos(t * 0.7) * 1.5;
  const breatheY = Math.cos(t * 1.15) * 3.0 + Math.sin(t * 0.6) * 1.5;
  const breatheRot = Math.sin(t * 0.9) * 0.35;

  const normalizedRig = String(rig).toLowerCase();

  let scale = 1;
  let translateX = breatheX;
  let translateY = breatheY;
  let rotateY = 0;
  let rotateX = 0;
  let rotateZ = breatheRot;
  let blurPx = 0;

  if (normalizedRig === "spring_dolly_in") {
    const p = spring({
      frame,
      fps,
      config: { damping: 14, stiffness: 110, mass: 0.95 },
    });
    const tail = spring({
      frame: Math.max(0, frame - Math.floor(durationInFrames * 0.45)),
      fps,
      config: { damping: 24, stiffness: 45, mass: 1.4 },
    });
    scale = interpolate(p, [0, 1], [0.84, 1.03]) + interpolate(tail, [0, 1], [0, 0.05]);
    translateY += interpolate(p, [0, 1], [48, 0]);
    rotateX = interpolate(p, [0, 1], [8, 0]);
  } else if (normalizedRig === "orbit_reveal") {
    const p = spring({
      frame,
      fps,
      config: { damping: 16, stiffness: 85, mass: 1.1 },
    });
    const settle = spring({
      frame: Math.max(0, frame - Math.floor(durationInFrames * 0.35)),
      fps,
      config: { damping: 22, stiffness: 50, mass: 1.2 },
    });
    scale = interpolate(p, [0, 1], [0.82, 1.02]) + interpolate(settle, [0, 1], [0, 0.03]);
    rotateY = interpolate(p, [0, 1], [-24, 4]) + interpolate(settle, [0, 1], [0, -3]);
    rotateX = interpolate(p, [0, 1], [12, 2]);
    translateX += interpolate(p, [0, 1], [-60, 0]);
  } else if (normalizedRig === "whip_pan") {
    const p = spring({
      frame,
      fps,
      config: { damping: 13, stiffness: 190, mass: 0.7 },
    });
    const prevP = spring({
      frame: Math.max(0, frame - 1),
      fps,
      config: { damping: 13, stiffness: 190, mass: 0.7 },
    });
    const velocity = Math.abs(p - prevP);
    translateX += interpolate(p, [0, 1], [width * 0.55, 0]);
    scale = interpolate(p, [0, 1], [1.14, 1.0]);
    rotateZ += interpolate(p, [0, 1], [-4.5, 0]);
    blurPx = Math.min(10, velocity * 42);
  } else if (normalizedRig === "match_cut") {
    const p = spring({
      frame,
      fps,
      config: { damping: 15, stiffness: 150, mass: 0.8 },
    });
    scale = interpolate(p, [0, 1], [1.28, 1.0]);
    rotateZ += interpolate(p, [0, 1], [6, 0]);
  } else if (normalizedRig === "macro_cursor_focus") {
    const p = spring({
      frame: Math.max(0, frame - Math.floor(durationInFrames * 0.14)),
      fps,
      config: { damping: 17, stiffness: 90, mass: 1.05 },
    });
    scale = interpolate(p, [0, 1], [0.96, 1.16]);
    const targetOffsetX = (0.5 - focusX) * width * 0.22;
    const targetOffsetY = (0.5 - focusY) * height * 0.22;
    translateX += interpolate(p, [0, 1], [0, targetOffsetX]);
    translateY += interpolate(p, [0, 1], [18, targetOffsetY]);
    rotateX = interpolate(p, [0, 1], [5, 1.5]);
  }

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        perspective: 1400,
        overflow: "hidden",
        position: "relative",
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          transformStyle: "preserve-3d",
          transform: `translate3d(${translateX.toFixed(2)}px, ${translateY.toFixed(2)}px, 0) scale(${scale.toFixed(4)}) rotateX(${rotateX.toFixed(2)}deg) rotateY(${rotateY.toFixed(2)}deg) rotateZ(${rotateZ.toFixed(2)}deg)`,
          filter: blurPx > 0.35 ? `blur(${blurPx.toFixed(2)}px)` : undefined,
          willChange: "transform",
        }}
      >
        {children}
      </div>
    </div>
  );
};
