/**
 * 范式 7：潮玩 3D 等轴积木世界（VoxelShowcase2D）
 * 响应“3D 积木感 + 彩色线条轨道 + 高清画中画”的 Vibemotion 创意表达：
 * - 深松石绿 × 焦糖珊瑚双色潮玩舞台（告别单调白底）
 * - 四周悬浮弹跳的多彩 3D 等轴测积木矩阵 + 虚线连接轨道
 * - 中央双层错落高清卡片（100% 锐利）+ 手绘波浪强调线
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "./types.js";

const VoxelBlock: React.FC<{
  cx: number;
  cy: number;
  size: number;
  palette: [string, string, string];
  scale?: number;
}> = ({ cx, cy, size, palette, scale = 1 }) => {
  const s = size * scale;
  const dx = s * 0.866;
  const dy = s * 0.5;
  return (
    <g>
      <polygon points={`${cx},${cy - s} ${cx + dx},${cy - dy} ${cx},${cy} ${cx - dx},${cy - dy}`} fill={palette[0]} stroke="#0F172A" strokeWidth={2} />
      <polygon points={`${cx - dx},${cy - dy} ${cx},${cy} ${cx},${cy + s} ${cx - dx},${cy + dy}`} fill={palette[1]} stroke="#0F172A" strokeWidth={2} />
      <polygon points={`${cx + dx},${cy - dy} ${cx},${cy} ${cx},${cy + s} ${cx + dx},${cy + dy}`} fill={palette[2]} stroke="#0F172A" strokeWidth={2} />
    </g>
  );
};

const PALETTES: [string, string, string][] = [
  ["#FDE047", "#F59E0B", "#B45309"],
  ["#FB7185", "#F43F5E", "#BE123C"],
  ["#34D399", "#10B981", "#047857"],
  ["#38BDF8", "#0EA5E9", "#0369A1"],
  ["#C084FC", "#A855F7", "#7E22CE"],
];

export const VoxelShowcase2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "积木般自由拼接 · 创意无限混搭");
  const urls = extractScreenshotUrls(spec);
  const t = frame / Math.max(1, fps);

  const voxelPositions = [
    { x: width * 0.1, y: height * 0.25, sz: 34, p: 0 },
    { x: width * 0.15, y: height * 0.34, sz: 24, p: 1 },
    { x: width * 0.08, y: height * 0.66, sz: 38, p: 2 },
    { x: width * 0.9, y: height * 0.24, sz: 36, p: 3 },
    { x: width * 0.86, y: height * 0.35, sz: 24, p: 4 },
    { x: width * 0.92, y: height * 0.64, sz: 40, p: 0 },
    { x: width * 0.5, y: height * 0.16, sz: 22, p: 1 },
  ];

  const card1In = spring({ frame: Math.max(0, frame - 4), fps, config: { damping: 14, stiffness: 120 } });
  const card2In = spring({ frame: Math.max(0, frame - 12), fps, config: { damping: 14, stiffness: 120 } });

  return (
    <AbsoluteFill
      style={{
        background: "radial-gradient(circle at 50% 42%, #134E4A 0%, #0D2E38 56%, #071923 100%)",
        overflow: "hidden",
        fontFamily: FONT_SANS,
      }}
    >
      {/* 暖珊瑚 + 金黄氛围光晕 */}
      <div
        style={{
          position: "absolute",
          left: width * 0.15 - 320,
          top: height * 0.2 - 320,
          width: 640,
          height: 640,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(251,113,133,0.24) 0%, rgba(251,113,133,0) 68%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: width * 0.84 - 340,
          top: height * 0.72 - 340,
          width: 680,
          height: 680,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(250,204,21,0.2) 0%, rgba(250,204,21,0) 68%)",
        }}
      />

      {/* 背景等轴网格 + 动态彩色轨道线 + 弹跳 3D 积木矩阵 */}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
        <defs>
          <pattern id="iso-dots" width="36" height="36" patternUnits="userSpaceOnUse">
            <circle cx="3" cy="3" r="1.5" fill="rgba(255,255,255,0.16)" />
          </pattern>
        </defs>
        <rect width={width} height={height} fill="url(#iso-dots)" />

        {/* 连接积木与舞台的彩色虚线轨道 */}
        <path
          d={`M ${width * 0.1} ${height * 0.25} Q ${width * 0.26} ${height * 0.16} ${width * 0.5} ${height * 0.16} T ${width * 0.9} ${height * 0.24}`}
          fill="none"
          stroke="#FDE047"
          strokeOpacity={0.45}
          strokeWidth={3}
          strokeDasharray="12 10"
          strokeDashoffset={-frame * 2}
        />
        <path
          d={`M ${width * 0.08} ${height * 0.66} Q ${width * 0.5} ${height * 0.78} ${width * 0.92} ${height * 0.64}`}
          fill="none"
          stroke="#FB7185"
          strokeOpacity={0.45}
          strokeWidth={3}
          strokeDasharray="10 10"
          strokeDashoffset={frame * 2}
        />

        {voxelPositions.map((v, i) => {
          const vp = spring({ frame: Math.max(0, frame - i * 3), fps, config: { damping: 11, stiffness: 130 } });
          const bob = Math.sin(t * 2.6 + i * 1.1) * 10;
          return <VoxelBlock key={i} cx={v.x} cy={v.y + bob} size={v.sz} palette={PALETTES[v.p]} scale={vp} />;
        })}
      </svg>

      {/* 顶部标题 + 手绘波浪下划线 */}
      <div style={{ position: "absolute", left: width * 0.06, top: height * 0.05, zIndex: 5 }}>
        <div style={{ fontFamily: FONT_MONO, fontSize: 14, color: "#FDE047", letterSpacing: 2.5, fontWeight: 800 }}>
          MODULAR VOXEL STAGE · 3D BLOCKS
        </div>
        <div style={{ fontSize: Math.round(height * 0.044), fontWeight: 900, color: "#FFF", marginTop: 4 }}>{headline}</div>
        <svg width={340} height={14} style={{ marginTop: 4 }}>
          <path d="M 2 7 Q 22 1, 42 7 T 82 7 T 122 7 T 162 7 T 202 7 T 242 7 T 282 7 T 322 7" fill="none" stroke="#FB7185" strokeWidth={4} strokeLinecap="round" />
        </svg>
      </div>

      {/* 中央双层错落高清卡片（原图 100% 锐利） */}
      <div
        style={{
          position: "absolute",
          left: width * 0.17,
          top: height * 0.22,
          width: width * 0.38,
          height: height * 0.48,
          borderRadius: 18,
          border: "4px solid #FDE047",
          background: "#0F172A",
          boxShadow: "12px 12px 0 #FB7185, 0 24px 50px rgba(0,0,0,0.5)",
          overflow: "hidden",
          transform: `translateY(${interpolate(card1In, [0, 1], [50, 0])}px) rotate(-2.2deg)`,
          opacity: card1In,
          zIndex: 4,
        }}
      >
        {urls[0] ? <img src={urls[0]} style={{ width: "100%", height: "100%", objectFit: "cover", imageRendering: "auto" }} /> : null}
      </div>

      <div
        style={{
          position: "absolute",
          right: width * 0.16,
          top: height * 0.27,
          width: width * 0.36,
          height: height * 0.46,
          borderRadius: 18,
          border: "4px solid #34D399",
          background: "#0F172A",
          boxShadow: "12px 12px 0 #38BDF8, 0 24px 50px rgba(0,0,0,0.5)",
          overflow: "hidden",
          transform: `translateY(${interpolate(card2In, [0, 1], [60, 0])}px) rotate(2.4deg)`,
          opacity: card2In,
          zIndex: 5,
        }}
      >
        {urls[1] || urls[0] ? (
          <img src={urls[1] || urls[0]} style={{ width: "100%", height: "100%", objectFit: "cover", imageRendering: "auto" }} />
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
