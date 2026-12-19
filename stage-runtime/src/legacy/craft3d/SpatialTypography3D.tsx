/**
 * 纯视觉冲击力的空间大字与航空/仿真级 HUD 遥测数据层（SpatialTypography3D）。
 * 彻底摒弃网页胶囊标签、圆角卡片与 SaaS 落地页元素；
 * 采用超细光学标尺线、实时跳动坐标/遥测读数与锐利无衬线空间大字。
 */

import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface SpatialTypography3DProps {
  headline?: string;
  subtext?: string;
  hudCode?: string;
  accentColor?: string;
  secondaryColor?: string;
  textColor?: string;
  subtextColor?: string;
  backdropColor?: string;
  metricValue?: number;
  metricSuffix?: string;
  metricLabel?: string;
  layout?: "bottom_editorial" | "center_hero" | "top_hud";
  springConfig?: { damping: number; stiffness: number; mass: number };
  reserveSubtitleZone?: boolean;
}

export const SpatialTypography3D: React.FC<SpatialTypography3DProps> = ({
  headline = "",
  subtext = "",
  hudCode = "SYS // 3D.SPATIAL.ENGINE",
  accentColor = "#38BDF8",
  secondaryColor = "#818CF8",
  textColor = "#F8FAFC",
  subtextColor = "#CBD5E1",
  backdropColor = "rgba(7, 11, 22, 0.72)",
  metricValue,
  metricSuffix = "",
  metricLabel = "",
  layout = "bottom_editorial",
  springConfig = { damping: 16, stiffness: 120, mass: 0.85 },
  reserveSubtitleZone = true,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / Math.max(1, fps);
  const isLandscape = width > height;
  const minDim = Math.min(width, height);

  const enter = spring({
    frame: Math.max(0, frame - 4),
    fps,
    config: springConfig,
  });

  // 实时跳动空间遥测读数（确定性计算）
  const altVal = (1240 + Math.sin(t * 2.3) * 185 + t * 42).toFixed(1);
  const latVal = (48.2082 + t * 0.0014).toFixed(4);
  const lonVal = (16.3738 + t * 0.0021).toFixed(4);
  const lineWidthPct = interpolate(enter, [0, 1], [0, 100]);

  const words = headline.includes(" ") ? headline.split(/\s+/) : [headline];

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        pointerEvents: "none",
        fontFamily: '"Inter", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif',
        WebkitFontSmoothing: "antialiased",
        color: textColor,
      }}
    >
      {/* 顶部极细光学 HUD 标尺线与遥测坐标（位于 y ~ 4.5% - 9%） */}
      <div
        style={{
          position: "absolute",
          top: isLandscape ? "4.6%" : "4.8%",
          left: "5.5%",
          right: "5.5%",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: Math.round(minDim * (isLandscape ? 0.017 : 0.018)),
          fontFamily: '"Consolas", "JetBrains Mono", monospace',
          letterSpacing: "0.14em",
          color: `${accentColor}EE`,
          borderBottom: `1px solid ${accentColor}40`,
          paddingBottom: 8,
        }}
      >
        <span>{hudCode}</span>
        <span>
          ALT {altVal}M // {latVal}N {lonVal}E
        </span>
      </div>

      {/* 四角极细光学取景 L 形标尺（严格收缩在视觉安全区内，底部避让 y: 78%~94% 字幕区） */}
      {[
        { top: "3.2%", left: "3.8%", borderTop: true, borderLeft: true },
        { top: "3.2%", right: "3.8%", borderTop: true, borderRight: true },
        { bottom: reserveSubtitleZone ? "24.5%" : "4.5%", left: "3.8%", borderBottom: true, borderLeft: true },
        { bottom: reserveSubtitleZone ? "24.5%" : "4.5%", right: "3.8%", borderBottom: true, borderRight: true },
      ].map((c, idx) => (
        <div
          key={`hud-corner-${idx}`}
          style={{
            position: "absolute",
            width: 24,
            height: 24,
            top: c.top,
            bottom: c.bottom,
            left: c.left,
            right: c.right,
            borderTop: c.borderTop ? `2px solid ${accentColor}99` : undefined,
            borderBottom: c.borderBottom ? `2px solid ${accentColor}99` : undefined,
            borderLeft: c.borderLeft ? `2px solid ${accentColor}99` : undefined,
            borderRight: c.borderRight ? `2px solid ${accentColor}99` : undefined,
          }}
        />
      ))}

      {/* 主标题与空间数据跳动层（严格位于视觉安全区 y: 10% ~ 76%，带柔和暗色高对比背板） */}
      <div
        style={{
          position: "absolute",
          left: "6%",
          right: "6%",
          maxWidth: isLandscape && layout !== "center_hero" ? "58%" : undefined,
          padding: layout === "center_hero" ? "26px 36px" : "18px 26px",
          borderRadius: 6,
          borderLeft: layout === "center_hero" ? undefined : `3px solid ${accentColor}`,
          background:
            layout === "center_hero"
              ? `radial-gradient(ellipse at center, ${backdropColor} 0%, rgba(0,0,0,0) 78%)`
              : `linear-gradient(90deg, ${backdropColor} 0%, ${backdropColor} 65%, rgba(0,0,0,0) 100%)`,
          ...(layout === "center_hero"
            ? { top: reserveSubtitleZone ? "43%" : "50%", transform: "translateY(-50%)", textAlign: "center" as const }
            : layout === "top_hud"
              ? { top: "12%", textAlign: "left" as const }
              : { bottom: reserveSubtitleZone ? "25.5%" : "11%", textAlign: "left" as const }),
        }}
      >
        {typeof metricValue === "number" ? (
          <div
            style={{
              marginBottom: 14,
              display: "flex",
              alignItems: "baseline",
              justifyContent: layout === "center_hero" ? "center" : "flex-start",
              gap: 14,
            }}
          >
            <span
              style={{
                fontSize: Math.round(minDim * 0.16),
                fontWeight: 900,
                lineHeight: 0.95,
                color: accentColor,
                textShadow: `0 0 42px ${accentColor}AA`,
                letterSpacing: "-0.04em",
              }}
            >
              {Math.round(interpolate(enter, [0, 1], [0, metricValue]))}
              {metricSuffix}
            </span>
            {metricLabel ? (
              <span
                style={{
                  fontSize: Math.round(minDim * 0.032),
                  fontWeight: 700,
                  letterSpacing: "0.08em",
                  color: "#E2E8F0",
                  textTransform: "uppercase",
                }}
              >
                {metricLabel}
              </span>
            ) : null}
          </div>
        ) : null}

        {headline ? (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: layout === "center_hero" ? "center" : "flex-start",
              gap: "8px 16px",
            }}
          >
            {words.map((word, idx) => {
              const wp = spring({
                frame: Math.max(0, frame - idx * 3),
                fps,
                config: { damping: 16, stiffness: 135, mass: 0.8 },
              });
              const isHighlight = words.length > 1 && idx === words.length - 1;
              return (
                <span key={`${word}-${idx}`} style={{ display: "inline-block", overflow: "hidden" }}>
                  <span
                    style={{
                      display: "inline-block",
                      fontSize: Math.round(
                        minDim * (layout === "center_hero" ? (isLandscape ? 0.082 : 0.09) : isLandscape ? 0.062 : 0.068)
                      ),
                      fontWeight: 900,
                      letterSpacing: "-0.025em",
                      lineHeight: 1.12,
                      color: isHighlight ? accentColor : textColor,
                      textShadow: isHighlight
                        ? `0 0 32px ${accentColor}99`
                        : "0 10px 34px rgba(2, 6, 23, 0.85)",
                      transform: `translateY(${interpolate(wp, [0, 1], [60, 0]).toFixed(1)}px)`,
                      opacity: interpolate(wp, [0, 0.35, 1], [0, 0.85, 1]),
                    }}
                  >
                    {word}
                  </span>
                </span>
              );
            })}
          </div>
        ) : null}

        {/* 空间激光扫描分割线 */}
        <div
          style={{
            marginTop: 14,
            marginBottom: 12,
            height: 2,
            width: `${lineWidthPct.toFixed(1)}%`,
            maxWidth: layout === "center_hero" ? 420 : 520,
            marginLeft: layout === "center_hero" ? "auto" : 0,
            marginRight: layout === "center_hero" ? "auto" : 0,
            background: `linear-gradient(90deg, ${accentColor} 0%, ${secondaryColor} 60%, transparent 100%)`,
            boxShadow: `0 0 18px ${accentColor}AA`,
          }}
        />

        {subtext ? (
          <div
            style={{
              fontSize: Math.round(minDim * (isLandscape ? 0.024 : 0.027)),
              fontWeight: 500,
              letterSpacing: "0.04em",
              color: subtextColor,
              textShadow: "0 4px 18px rgba(2, 6, 23, 0.9)",
            }}
          >
            {subtext}
          </div>
        ) : null}
      </div>
    </div>
  );
};
