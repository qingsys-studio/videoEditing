/**
 * SharpUiFocusStage2D（sharp_2d 高保真产品 UI 像素级锐利演示舞台）：
 * 铁律：原图清晰度神圣不可侵犯（全链零模糊、零 Bloom、零色差），
 * 原生消费 SequenceFrameAnalyzer 产出的 focus_bbox [x, y, w, h] 做平滑局部放大聚焦与高亮框标定。
 */

import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from "../../bridge/remotion-shim";

export interface SharpUiFocusStageProps {
  title?: string;
  badge?: string;
  imageUrl?: string;
  focusBbox?: [number, number, number, number] | null;
  background?: string;
  accentColor?: string;
  cutStartSec: number;
  cutEndSec: number;
}

export const SharpUiFocusStage2D: React.FC<SharpUiFocusStageProps> = ({
  title = "高清产品交互演示",
  badge = "SHARP 2D · PIXEL-PERFECT",
  imageUrl,
  focusBbox,
  background = "#0b101b",
  accentColor = "#38bdf8",
  cutStartSec,
  cutEndSec,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const timeSec = frame / Math.max(1, fps);
  const span = Math.max(0.2, cutEndSec - cutStartSec);
  const progress = Math.min(1, Math.max(0, (timeSec - cutStartSec) / span));

  // 平滑推镜聚焦到 diff_bbox（前 25% 展示全景，25%~80% 平滑放大聚焦热区，后段稳住）
  const zoomCurve = Easing.inOut(Easing.cubic)(
    interpolate(progress, [0.18, 0.55], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
  );

  let targetScale = 1.0;
  let originX = 50;
  let originY = 50;
  if (focusBbox && focusBbox.length === 4) {
    const [bx, by, bw, bh] = focusBbox;
    originX = Math.min(88, Math.max(12, (bx + bw * 0.5) * 100));
    originY = Math.min(88, Math.max(12, (by + bh * 0.5) * 100));
    const desired = Math.min(1.85, Math.max(1.22, 0.58 / Math.max(bw, bh, 0.2)));
    targetScale = interpolate(zoomCurve, [0, 1], [1.0, desired]);
  } else {
    targetScale = interpolate(progress, [0, 1], [1.0, 1.06]);
  }

  return (
    <AbsoluteFill
      style={{
        background,
        padding: "56px 84px 110px",
        boxSizing: "border-box",
        justifyContent: "space-between",
      }}
    >
      {/* 顶部极简标题栏 */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", zIndex: 10 }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 700, color: accentColor, letterSpacing: 1.8 }}>{badge}</div>
          <div style={{ fontSize: 34, fontWeight: 800, color: "#f8fafc", marginTop: 4 }}>{title}</div>
        </div>
        {focusBbox && (
          <div
            style={{
              padding: "6px 14px",
              borderRadius: 999,
              border: `1px solid ${accentColor}66`,
              background: "rgba(15, 23, 42, 0.78)",
              color: "#e2e8f0",
              fontSize: 13,
              fontFamily: "Consolas, monospace",
            }}
          >
            ROI [{focusBbox.map((v) => v.toFixed(2)).join(", ")}] · {targetScale.toFixed(2)}x
          </div>
        )}
      </div>

      {/* 高保真 UI 展示视窗（严格零滤镜、零模糊，保护像素锐利度） */}
      <div
        style={{
          position: "relative",
          flex: 1,
          marginTop: 22,
          borderRadius: 20,
          overflow: "hidden",
          border: "1px solid rgba(148, 163, 184, 0.28)",
          background: "#0f172a",
          boxShadow: "0 24px 64px rgba(0, 0, 0, 0.52)",
        }}
      >
        <div
          style={{
            position: "relative",
            width: "100%",
            height: "100%",
            transformOrigin: `${originX}% ${originY}%`,
            transform: `scale(${targetScale})`,
          }}
        >
          {imageUrl ? (
            <Img
              src={imageUrl}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "contain",
                display: "block",
              }}
            />
          ) : (
            <div
              style={{
                width: "100%",
                height: "100%",
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
                alignItems: "center",
                background: "linear-gradient(135deg, #111827 0%, #1e293b 100%)",
                color: "#e2e8f0",
                gap: 14,
              }}
            >
              <div style={{ fontSize: 22, fontWeight: 700, color: accentColor }}>高保真 UI 视窗就绪</div>
              <div style={{ fontSize: 16, color: "#94a3b8" }}>导入软件连拍截图或录屏后将在此 1:1 像素级锐利呈现</div>
            </div>
          )}

          {/* 动态高亮聚焦框（标定 SequenceFrameAnalyzer 检出的交互热区） */}
          {focusBbox && zoomCurve > 0.15 && (
            <div
              style={{
                position: "absolute",
                left: `${focusBbox[0] * 100}%`,
                top: `${focusBbox[1] * 100}%`,
                width: `${focusBbox[2] * 100}%`,
                height: `${focusBbox[3] * 100}%`,
                border: `3px solid ${accentColor}`,
                borderRadius: 12,
                boxShadow: `0 0 0 4px ${accentColor}33`,
                opacity: zoomCurve,
                pointerEvents: "none",
                boxSizing: "border-box",
              }}
            />
          )}
        </div>
      </div>
    </AbsoluteFill>
  );
};
