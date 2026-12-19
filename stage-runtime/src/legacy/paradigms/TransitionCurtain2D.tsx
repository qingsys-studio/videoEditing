/**
 * 大师级花式物理转场引擎（TransitionCurtain2D）：
 * 6 种高张力视觉转场（赛博 RGB 故障切片、漫天 3D 积木爆裂清屏、全息彩虹光刀劈屏、
 * 东方巨笔泼墨横扫、3D 立体百叶窗波浪翻折、二次元星爆冲击帧），彻底消灭平庸切镜！
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ShotSpecInput } from "../types.js";

const VOXEL_COLORS: [string, string, string][] = [
  ["#FDE047", "#F59E0B", "#B45309"],
  ["#FB7185", "#F43F5E", "#BE123C"],
  ["#34D399", "#10B981", "#047857"],
  ["#38BDF8", "#0EA5E9", "#0369A1"],
  ["#C084FC", "#A855F7", "#7E22CE"],
];

export const TransitionCurtain2D: React.FC<{ spec: ShotSpecInput }> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const container = String(spec.motion_spec?.stage_container || "").toLowerCase();
  const explicitFx = String((spec.motion_spec?.props || {}).transition_fx || "").toLowerCase();

  const mode =
    explicitFx ||
    (container === "laser_prism"
      ? "laser_prism_wipe"
      : container === "zen_ink"
        ? "ink_brush_sweep"
        : container === "voxel_stage"
          ? "voxel_shatter"
          : container === "kinetic_type"
            ? "glitch_slice"
            : container === "data_story"
              ? "blinds_3d_flip"
              : container === "comic_panel"
                ? "comic_speed_slam"
                : "none");

  if (mode === "none") return null;

  // 1. 漫天 3D 彩色等轴积木爆裂清屏转场（16 帧）
  if (mode === "voxel_shatter") {
    if (frame >= 16) return null;
    const p = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
    const cols = 6;
    const rows = 4;
    return (
      <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden", zIndex: 45 }}>
        <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
          {Array.from({ length: cols * rows }).map((_, idx) => {
            const c = idx % cols;
            const r = Math.floor(idx / cols);
            const cx0 = ((c + 0.5) / cols) * width;
            const cy0 = ((r + 0.5) / rows) * height;
            const dirX = cx0 - width * 0.5;
            const dirY = cy0 - height * 0.5;
            const burst = interpolate(p, [0, 1], [0, 1.35]);
            const cx = cx0 + dirX * burst;
            const cy = cy0 + dirY * burst;
            const s = interpolate(p, [0, 0.7, 1], [width * 0.085, width * 0.06, 0]);
            const op = interpolate(frame, [0, 10, 16], [1, 0.85, 0], { extrapolateRight: "clamp" });
            const pal = VOXEL_COLORS[idx % VOXEL_COLORS.length];
            const dx = s * 0.866;
            const dy = s * 0.5;
            return (
              <g key={idx} opacity={op}>
                <polygon points={`${cx},${cy - s} ${cx + dx},${cy - dy} ${cx},${cy} ${cx - dx},${cy - dy}`} fill={pal[0]} stroke="#0F172A" strokeWidth={2} />
                <polygon points={`${cx - dx},${cy - dy} ${cx},${cy} ${cx},${cy + s} ${cx - dx},${cy + dy}`} fill={pal[1]} stroke="#0F172A" strokeWidth={2} />
                <polygon points={`${cx + dx},${cy - dy} ${cx},${cy} ${cx},${cy + s} ${cx + dx},${cy + dy}`} fill={pal[2]} stroke="#0F172A" strokeWidth={2} />
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  // 2. 赛博 RGB 故障切片撕裂转场（14 帧）
  if (mode === "glitch_slice") {
    if (frame >= 14) return null;
    const prog = frame / 14;
    const op = interpolate(frame, [0, 8, 14], [0.95, 0.7, 0], { extrapolateRight: "clamp" });
    return (
      <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden", zIndex: 45, opacity: op }}>
        {Array.from({ length: 8 }).map((_, i) => {
          const sliceH = height / 8;
          const dir = i % 2 === 0 ? 1 : -1;
          const shift = dir * interpolate(prog, [0, 1], [width * 0.15, width * 1.15]);
          const col = i % 3 === 0 ? "#BEF264" : i % 3 === 1 ? "#FF5E3A" : "#22D3EE";
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                top: i * sliceH,
                left: 0,
                width: "100%",
                height: sliceH + 2,
                transform: `translateX(${shift}px)`,
                background: i % 2 === 0 ? "#09090D" : col,
                borderTop: `3px solid ${col}`,
                boxShadow: `${dir * 16}px 0 0 rgba(255,46,99,0.55)`,
              }}
            />
          );
        })}
      </AbsoluteFill>
    );
  }

  // 3. 全息彩虹棱镜双光刀劈屏转场（15 帧）
  if (mode === "laser_prism_wipe") {
    if (frame >= 15) return null;
    const p = interpolate(frame, [0, 15], [0, 1], { extrapolateRight: "clamp" });
    const x1 = interpolate(p, [0, 1], [-width * 0.5, width * 1.3]);
    const x2 = interpolate(p, [0, 1], [width * 1.3, -width * 0.5]);
    const op = interpolate(frame, [0, 4, 15], [0.95, 0.85, 0], { extrapolateRight: "clamp" });
    return (
      <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden", zIndex: 45, opacity: op }}>
        <div
          style={{
            position: "absolute",
            top: -height * 0.25,
            left: x1,
            width: width * 0.42,
            height: height * 1.5,
            transform: "skewX(-24deg)",
            background: "linear-gradient(90deg, transparent, #22D3EE, #FFFFFF, #F472B6, transparent)",
          }}
        />
        <div
          style={{
            position: "absolute",
            top: -height * 0.25,
            left: x2,
            width: width * 0.3,
            height: height * 1.5,
            transform: "skewX(24deg)",
            background: "linear-gradient(90deg, transparent, #A855F7, #BEF264, transparent)",
          }}
        />
      </AbsoluteFill>
    );
  }

  // 4. 东方泼墨巨笔横扫转场（16 帧）
  if (mode === "ink_brush_sweep") {
    if (frame >= 16) return null;
    const p = interpolate(frame, [0, 16], [0, 1], { extrapolateRight: "clamp" });
    const sweep = interpolate(p, [0, 1], [-width * 0.2, width * 1.25]);
    const op = interpolate(frame, [0, 9, 16], [0.95, 0.72, 0], { extrapolateRight: "clamp" });
    return (
      <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden", zIndex: 45, opacity: op }}>
        <div
          style={{
            position: "absolute",
            inset: 0,
            transform: `translateX(${sweep}px)`,
            background: "linear-gradient(90deg, rgba(14,36,40,0) 0%, rgba(14,36,40,0.96) 28%, rgba(45,106,99,0.88) 65%, rgba(232,230,220,0) 100%)",
          }}
        />
      </AbsoluteFill>
    );
  }

  // 5. 3D 立体百叶窗波浪翻折转场（15 帧）
  if (mode === "blinds_3d_flip") {
    if (frame >= 15) return null;
    const stripes = 10;
    const sw = width / stripes;
    return (
      <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden", zIndex: 45 }}>
        {Array.from({ length: stripes }).map((_, i) => {
          const localF = Math.max(0, frame - i * 0.6);
          const scaleX = interpolate(localF, [0, 8], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          if (scaleX <= 0.01) return null;
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                top: 0,
                left: i * sw,
                width: sw + 2,
                height: "100%",
                transform: `scaleX(${scaleX})`,
                transformOrigin: "center center",
                background: i % 2 === 0
                  ? "linear-gradient(180deg, #1E1B4B 0%, #312E81 50%, #0F172A 100%)"
                  : "linear-gradient(180deg, #0E7490 0%, #1E1B4B 100%)",
                borderRight: "2px solid rgba(34,211,238,0.5)",
              }}
            />
          );
        })}
      </AbsoluteFill>
    );
  }

  // 6. 二次元星爆闪电冲击帧转场（12 帧）
  if (frame >= 12) return null;
  const p = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  const scale = interpolate(p, [0, 0.35, 1], [0.2, 1.4, 2.4]);
  const op = interpolate(frame, [0, 5, 12], [1, 0.85, 0], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden", zIndex: 45, opacity: op }}>
      <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
        <g transform={`translate(${width / 2},${height / 2}) scale(${scale}) rotate(${frame * 12})`}>
          <path
            d="M 0 -260 L 55 -75 L 250 -110 L 95 25 L 230 190 L 30 95 L -65 260 L -75 75 L -260 65 L -95 -35 L -210 -200 L -35 -95 Z"
            fill="#FF2E63"
            stroke="#22D3EE"
            strokeWidth={14}
          />
        </g>
      </svg>
    </AbsoluteFill>
  );
};
