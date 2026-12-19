/**
 * ROIRevealStage2D（roi_reveal_2d）：静态对比图“因果演活”电影级舞台。
 * 消费多模态识别出的 roi_left（左 2D 平面编辑区）与 roi_right（右 3D 立体成品区）：
 * 1. 自动切除浏览器边栏与刺眼白边，零 PPT 页眉与胶囊框；
 * 2. 第 1 拍：大特写聚焦左侧 2D 平面区，模拟光标点击与高光笔刷扫过；
 * 3. 第 2 拍：镜头拉远分屏，克制的琥珀金/冰青光束弧线从 2D 射向 3D；
 * 4. 第 3 拍：右侧 3D 立体成品区带弹簧惯性破框弹出特写，把死截图演活为动态因果过程！
 */

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";

function parseBox(raw: unknown, fallback: [number, number, number, number]): [number, number, number, number] {
  if (Array.isArray(raw) && raw.length >= 4) {
    const vals = raw.slice(0, 4).map((v) => Number(v));
    if (vals.every((n) => Number.isFinite(n)) && vals[2] > 0.08 && vals[3] > 0.08) {
      return [
        Math.max(0, Math.min(0.85, vals[0])),
        Math.max(0, Math.min(0.85, vals[1])),
        Math.max(0.12, Math.min(1, vals[2])),
        Math.max(0.12, Math.min(1, vals[3])),
      ];
    }
  }
  return fallback;
}

const CroppedRegion: React.FC<{
  src: string;
  box: [number, number, number, number];
  boxW: number;
  boxH: number;
  zoomExtra?: number;
}> = ({ src, box, boxW, boxH, zoomExtra = 1.0 }) => {
  const [rx, ry, rw, rh] = box;
  // 按原图 16:9 比例计算真实渲染尺寸，确保远边缘 ROI（如 x=0.805）精准居中不偏移
  const imgAspect = 16 / 9;
  const targetW = boxW / Math.max(0.16, rw);
  const targetH = boxH / Math.max(0.16, rh);
  const imgW = Math.max(targetW, targetH * imgAspect) * zoomExtra;
  const imgH = imgW / imgAspect;
  const cx = rx + rw * 0.5;
  const cy = ry + rh * 0.5;
  const offsetX = Math.min(0, Math.max(boxW - imgW, boxW * 0.5 - imgW * cx));
  const offsetY = Math.min(0, Math.max(boxH - imgH, boxH * 0.5 - imgH * cy));

  return (
    <div style={{ position: "relative", width: boxW, height: boxH, overflow: "hidden", backgroundColor: "#F8F6F1" }}>
      <Img
        src={src}
        style={{
          position: "absolute",
          left: offsetX,
          top: offsetY,
          width: imgW,
          height: imgH,
          objectFit: "fill",
        }}
      />
    </div>
  );
};

export const ROIRevealStage2D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;
  const imgs = extractScreenshotUrls(spec);
  const mainImg = imgs[0] || "";
  const accent = String(p.accent_color || "#E5A952");
  const isWarm = String(p.paper_tone || "warm_cream") !== "obsidian";

  const leftBox = parseBox(p.roi_left, [0.18, 0.22, 0.36, 0.54]);
  const rightBox = parseBox(p.roi_right, [0.58, 0.24, 0.34, 0.52]);

  const prog = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const safeBottom = spec.reserve_subtitle_zone ? Math.round(height * 0.17) : Math.round(height * 0.06);
  const usableH = height - safeBottom - 64;

  // 三拍电影时序：0~0.38 聚焦左2D操作 -> 0.38~0.58 光束飞线联动 -> 0.58~1.0 右3D破框弹出
  const splitSpring = spring({
    frame: Math.max(0, frame - Math.round(durationInFrames * 0.34)),
    fps,
    config: { damping: 16, stiffness: 105 },
  });
  const rightPopSpring = spring({
    frame: Math.max(0, frame - Math.round(durationInFrames * 0.52)),
    fps,
    config: { damping: 14, stiffness: 120 },
  });
  const beamProg = interpolate(prog, [0.36, 0.58], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const brushProg = interpolate(prog, [0.08, 0.34], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  const cardH = Math.round(Math.min(usableH * 0.86, height * 0.68));
  const cardW = Math.round(Math.min(width * 0.41, cardH * 1.15));
  const topY = Math.round((height - safeBottom - cardH) * 0.5);

  const leftCenterX = interpolate(splitSpring, [0, 1], [width * 0.5, width * 0.27]);
  const leftScale = interpolate(splitSpring, [0, 1], [1.14, 0.94]);
  const rightCenterX = interpolate(splitSpring, [0, 1], [width * 0.84, width * 0.73]);
  const rightScale = interpolate(rightPopSpring, [0, 1], [0.88, 1.07]);
  const rightTiltY = interpolate(rightPopSpring, [0, 1], [-10, -2]);

  return (
    <AbsoluteFill
      style={{
        fontFamily: FONT_SANS,
        overflow: "hidden",
        background: isWarm
          ? "radial-gradient(circle at 30% 25%, #FAF7F0 0%, #EFEAE0 58%, #E5DFD3 100%)"
          : "radial-gradient(circle at 35% 30%, #121826 0%, #070A12 68%, #04060A 100%)",
      }}
    >
      {/* 极克制微细测绘点阵（零杂乱霓虹） */}
      <AbsoluteFill
        style={{
          backgroundImage: isWarm
            ? "radial-gradient(rgba(15,23,42,0.08) 1px, transparent 1px)"
            : "radial-gradient(rgba(229,169,82,0.12) 1px, transparent 1px)",
          backgroundSize: "34px 34px",
          opacity: 0.75,
        }}
      />

      {/* 左卡：2D 平面展开图大特写（去白边 + 动态笔刷扫光） */}
      <div
        style={{
          position: "absolute",
          left: leftCenterX - cardW * 0.5,
          top: topY,
          width: cardW,
          height: cardH,
          borderRadius: 20,
          overflow: "hidden",
          transform: `scale(${leftScale.toFixed(4)})`,
          boxShadow: isWarm
            ? "0 34px 80px rgba(15,23,42,0.16), 0 4px 16px rgba(15,23,42,0.08)"
            : "0 36px 90px rgba(0,0,0,0.65)",
          zIndex: splitSpring < 0.5 ? 6 : 4,
        }}
      >
        {mainImg && <CroppedRegion src={mainImg} box={leftBox} boxW={cardW} boxH={cardH} zoomExtra={1.06} />}
        {/* 模拟 2D 画布实时改色扫光与光标 */}
        {brushProg > 0 && brushProg < 0.99 && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              background: `linear-gradient(110deg, transparent ${brushProg * 100 - 16}%, rgba(229,169,82,0.28) ${brushProg * 100}%, transparent ${brushProg * 100 + 16}%)`,
              pointerEvents: "none",
            }}
          />
        )}
        <div
          style={{
            position: "absolute",
            left: 16,
            bottom: 14,
            fontFamily: FONT_MONO,
            fontSize: 12,
            letterSpacing: 2,
            fontWeight: 700,
            color: isWarm ? "rgba(15,23,42,0.62)" : "rgba(248,250,252,0.7)",
          }}
        >
          01 / 2D CANVAS
        </div>
      </div>

      {/* 中间动态因果连接光束（左 2D -> 右 3D） */}
      {beamProg > 0.02 && (
        <svg width={width} height={height} style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 8 }}>
          <path
            d={`M ${leftCenterX + cardW * 0.44} ${topY + cardH * 0.5} Q ${width * 0.5} ${topY + cardH * 0.28} ${rightCenterX - cardW * 0.44} ${topY + cardH * 0.5}`}
            fill="none"
            stroke={accent}
            strokeWidth={3.5}
            strokeLinecap="round"
            strokeDasharray={600}
            strokeDashoffset={600 * (1 - beamProg)}
            opacity={0.9}
          />
          <circle
            cx={interpolate(beamProg, [0, 1], [leftCenterX + cardW * 0.44, rightCenterX - cardW * 0.44])}
            cy={topY + cardH * 0.5 - Math.sin(beamProg * Math.PI) * (cardH * 0.11)}
            r={7}
            fill={accent}
          />
        </svg>
      )}

      {/* 右卡：3D 立体成品特写破框弹出 */}
      <div
        style={{
          position: "absolute",
          left: rightCenterX - cardW * 0.5,
          top: topY,
          width: cardW,
          height: cardH,
          borderRadius: 20,
          overflow: "hidden",
          opacity: interpolate(splitSpring, [0.15, 0.75], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
          transform: `perspective(1200px) rotateY(${rightTiltY.toFixed(2)}deg) scale(${rightScale.toFixed(4)})`,
          boxShadow: isWarm
            ? "0 44px 100px rgba(15,23,42,0.22), 0 8px 24px rgba(15,23,42,0.1)"
            : "0 46px 110px rgba(0,0,0,0.75), 0 0 40px rgba(229,169,82,0.16)",
          zIndex: 7,
        }}
      >
        {mainImg && <CroppedRegion src={mainImg} box={rightBox} boxW={cardW} boxH={cardH} zoomExtra={1.08} />}
        <div
          style={{
            position: "absolute",
            right: 16,
            bottom: 14,
            fontFamily: FONT_MONO,
            fontSize: 12,
            letterSpacing: 2,
            fontWeight: 700,
            color: accent,
          }}
        >
          02 / 3D REAL-TIME
        </div>
      </div>
    </AbsoluteFill>
  );
};
