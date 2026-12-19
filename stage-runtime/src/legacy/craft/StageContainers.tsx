/**
 * 5 种产品宣发舞台容器（StageContainers — 9:16 竖屏饱满堆叠升级版）：
 * 1. particle_metaphor  : 粒子流与矢量场坍缩隐喻 + 卖点角标 + 动力学大字
 * 2. glass_browser_3d   : 强 3D 入场倾角磨砂玻璃浏览器 + 双掠光 + 底部动态卖点卡片堆叠
 * 3. device_mockup_float: 悬浮立体设备框 + 卖点角标 + 底部功能胶囊
 * 4. macro_magnifier    : 微距交互舞台 + 弹簧光标 + 2.2x 放大镜 + 实时状态反馈卡片
 * 5. kinetic_headline   : 双层旋转几何光环 + 背光光晕 + 发光数据卡片 + 行动呼吁胶囊
 */

import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { MotionSpec } from "../types.js";

export interface StageContainerRenderProps {
  motionSpec: MotionSpec;
  isLight: boolean;
}

function getAccent(spec: MotionSpec): string {
  return String(spec.props?.accent_color || "#38BDF8");
}

function getHeadline(spec: MotionSpec): string {
  return String(spec.props?.headline || spec.props?.title || spec.template_id || "Product Launch");
}

function getSubtext(spec: MotionSpec): string {
  return String(spec.props?.subtext || spec.visual_metaphor || "");
}

function getBadgeText(spec: MotionSpec, fallback: string): string {
  return String(spec.props?.badge || fallback);
}

function getFeatureCards(spec: MotionSpec, fallback: Array<{ title: string; desc: string }>): Array<{ title: string; desc: string }> {
  const raw = spec.props?.feature_cards;
  if (Array.isArray(raw) && raw.length > 0) {
    return raw
      .filter((x): x is Record<string, unknown> => Boolean(x && typeof x === "object"))
      .slice(0, 3)
      .map((x) => ({
        title: String(x.title || ""),
        desc: String(x.desc || ""),
      }));
  }
  return fallback;
}

const TopBadgePill: React.FC<{ text: string; accent: string; isLight: boolean }> = ({
  text,
  accent,
  isLight,
}) => (
  <div
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 10,
      padding: "10px 22px",
      borderRadius: 999,
      background: isLight ? "rgba(255,255,255,0.82)" : "rgba(15, 23, 42, 0.72)",
      border: `1.5px solid ${accent}66`,
      boxShadow: `0 8px 28px ${accent}22`,
      fontSize: 22,
      fontWeight: 700,
      letterSpacing: "0.08em",
      color: isLight ? "#0F172A" : accent,
      textTransform: "uppercase",
    }}
  >
    <span
      style={{
        width: 10,
        height: 10,
        borderRadius: "50%",
        background: accent,
        boxShadow: `0 0 12px ${accent}`,
      }}
    />
    {text}
  </div>
);

// ---------------------------------------------------------------------------
// 1. particle_metaphor: 饱满粒子流磁吸坍缩 + 顶部角标 + 底部动力学标题块
// ---------------------------------------------------------------------------
export const ParticleMetaphorStage: React.FC<StageContainerRenderProps> = ({
  motionSpec,
  isLight,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const accent = getAccent(motionSpec);
  const headline = getHeadline(motionSpec);
  const subtext = getSubtext(motionSpec);
  const badge = getBadgeText(motionSpec, "KINETIC LAUNCH");

  const collapse = spring({
    frame: Math.max(0, frame - 3),
    fps,
    config: { damping: 14, stiffness: 95, mass: 1.0 },
  });
  const titlePop = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: { damping: 16, stiffness: 120, mass: 0.85 },
  });

  const cx = width * 0.5;
  const cy = height * 0.44;
  const minDim = Math.min(width, height);
  const particles = Array.from({ length: 54 }, (_, i) => {
    const angle = (i / 54) * Math.PI * 2 + Math.sin(i * 1.7) * 0.45;
    const scatterRadius = minDim * (0.34 + ((i * 37) % 100) / 220);
    const orbitRadius = minDim * (0.08 + (i % 6) * 0.032);
    const curRadius = interpolate(collapse, [0, 1], [scatterRadius, orbitRadius]);
    const spin = angle + (frame / fps) * (0.65 + (i % 4) * 0.14);
    const px = cx + Math.cos(spin) * curRadius;
    const py = cy + Math.sin(spin) * curRadius * 0.86;
    const r = interpolate(collapse, [0, 1], [4.5 + (i % 5) * 2.2, 3.6 + (i % 3) * 1.8]);
    return { px, py, r, i };
  });

  const coreScale = interpolate(collapse, [0, 1], [0.28, 1.08]);
  const outerRing = interpolate(collapse, [0, 1], [minDim * 0.44, minDim * 0.25]);
  const innerRing = interpolate(collapse, [0, 1], [minDim * 0.32, minDim * 0.16]);

  return (
    <div style={{ width: "100%", height: "100%", position: "relative" }}>
      <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
        <defs>
          <radialGradient id="vew-core-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={accent} stopOpacity={0.95} />
            <stop offset="48%" stopColor={accent} stopOpacity={0.38} />
            <stop offset="100%" stopColor={accent} stopOpacity={0} />
          </radialGradient>
        </defs>

        {particles.map((p, idx) =>
          idx % 2 === 0 ? (
            <line
              key={`l-${p.i}`}
              x1={p.px}
              y1={p.py}
              x2={cx}
              y2={cy}
              stroke={accent}
              strokeOpacity={interpolate(collapse, [0, 1], [0.1, 0.38])}
              strokeWidth={1.6}
            />
          ) : null
        )}

        <circle
          cx={cx}
          cy={cy}
          r={outerRing}
          fill="none"
          stroke={accent}
          strokeOpacity={0.45}
          strokeWidth={2.5}
          strokeDasharray="14 10"
          transform={`rotate(${(frame * 1.4).toFixed(1)} ${cx} ${cy})`}
        />
        <circle
          cx={cx}
          cy={cy}
          r={innerRing}
          fill="none"
          stroke="#A5B4FC"
          strokeOpacity={0.5}
          strokeWidth={2}
          strokeDasharray="6 8"
          transform={`rotate(${(-frame * 2.1).toFixed(1)} ${cx} ${cy})`}
        />

        <circle cx={cx} cy={cy} r={minDim * 0.26 * coreScale} fill="url(#vew-core-glow)" />

        {particles.map((p) => (
          <circle
            key={`p-${p.i}`}
            cx={p.px}
            cy={p.py}
            r={p.r}
            fill={p.i % 3 === 0 ? accent : p.i % 3 === 1 ? "#A5B4FC" : isLight ? "#1E293B" : "#F1F5F9"}
            fillOpacity={0.9}
          />
        ))}
      </svg>

      {/* 顶部卖点角标 */}
      <div
        style={{
          position: "absolute",
          top: "12%",
          left: 0,
          right: 0,
          display: "flex",
          justifyContent: "center",
          opacity: interpolate(titlePop, [0, 0.5, 1], [0, 0.9, 1]),
          transform: `translateY(${interpolate(titlePop, [0, 1], [-26, 0]).toFixed(1)}px)`,
        }}
      >
        <TopBadgePill text={badge} accent={accent} isLight={isLight} />
      </div>

      {/* 底部饱满动力学主标题卡片 */}
      <div
        style={{
          position: "absolute",
          left: "7%",
          right: "7%",
          bottom: "13%",
          textAlign: "center",
          padding: "30px 28px",
          borderRadius: 28,
          background: isLight ? "rgba(255,255,255,0.78)" : "rgba(15, 23, 42, 0.68)",
          border: `1.5px solid ${accent}44`,
          boxShadow: `0 24px 60px rgba(2, 6, 23, 0.48)`,
          transform: `translateY(${interpolate(titlePop, [0, 1], [52, 0]).toFixed(1)}px) scale(${interpolate(titlePop, [0, 1], [0.92, 1]).toFixed(3)})`,
          opacity: interpolate(titlePop, [0, 0.4, 1], [0, 0.85, 1]),
        }}
      >
        <div
          style={{
            fontSize: Math.round(minDim * 0.078),
            fontWeight: 900,
            letterSpacing: "-0.025em",
            lineHeight: 1.15,
            color: isLight ? "#0F172A" : "#FFFFFF",
            textShadow: isLight ? "none" : `0 12px 40px ${accent}55`,
          }}
        >
          {headline}
        </div>
        {subtext ? (
          <div
            style={{
              marginTop: 16,
              fontSize: Math.round(minDim * 0.03),
              fontWeight: 500,
              color: isLight ? "#475569" : "#CBD5E1",
            }}
          >
            {subtext}
          </div>
        ) : null}
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// 2. glass_browser_3d: 9:16 上下饱满堆叠（顶部角标+大字 / 中央强 3D 浏览器 / 底部卖点卡片）
// ---------------------------------------------------------------------------
export const GlassBrowser3DStage: React.FC<StageContainerRenderProps> = ({
  motionSpec,
  isLight,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const accent = getAccent(motionSpec);
  const headline = getHeadline(motionSpec);
  const subtext = getSubtext(motionSpec);
  const badge = getBadgeText(motionSpec, "INTERFACE REVEAL");
  const imgUrl = motionSpec.props?.screenshot_data_url;
  const featureCards = getFeatureCards(motionSpec, [
    { title: "全链路自动化", desc: "蓝图规划 · 智能装配" },
    { title: "像素级质检门禁", desc: "响度校准 · 零黑边" },
  ]);

  const enter = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 88, mass: 1.05 },
  });
  const sweep = spring({
    frame: Math.max(0, frame - 6),
    fps,
    config: { damping: 20, stiffness: 48, mass: 1.1 },
  });

  const isPortrait = height > width;
  const minDim = Math.min(width, height);
  const cardW = isPortrait ? width * 0.91 : width * 0.74;
  const chromeHeight = 46;
  const cardH = isPortrait ? Math.round(cardW * 0.62) + chromeHeight : Math.round(height * 0.6);
  const sweepPos = interpolate(sweep, [0, 1], [-55, 165]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: isPortrait ? 34 : 20,
        padding: isPortrait ? "9% 4.5%" : "4%",
        boxSizing: "border-box",
      }}
    >
      {/* 顶部角标 + 大字主副标题 */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          gap: 14,
          opacity: interpolate(enter, [0, 0.5, 1], [0, 0.9, 1]),
          transform: `translateY(${interpolate(enter, [0, 1], [-28, 0]).toFixed(1)}px)`,
        }}
      >
        <TopBadgePill text={badge} accent={accent} isLight={isLight} />
        <div
          style={{
            fontSize: Math.round(minDim * 0.064),
            fontWeight: 900,
            letterSpacing: "-0.025em",
            lineHeight: 1.14,
            color: isLight ? "#0F172A" : "#FFFFFF",
          }}
        >
          {headline}
        </div>
        {subtext ? (
          <div
            style={{
              fontSize: Math.round(minDim * 0.027),
              fontWeight: 500,
              color: isLight ? "#475569" : "#CBD5E1",
            }}
          >
            {subtext}
          </div>
        ) : null}
      </div>

      {/* 中景：大幅度 3D 入场倾角磨砂玻璃浏览器 */}
      <div
        style={{
          width: cardW,
          height: cardH,
          borderRadius: 26,
          overflow: "hidden",
          position: "relative",
          background: isLight ? "rgba(255,255,255,0.88)" : "rgba(15, 23, 42, 0.84)",
          border: `2px solid ${isLight ? "rgba(15,23,42,0.14)" : `${accent}77`}`,
          boxShadow: isLight
            ? "0 38px 90px rgba(15, 23, 42, 0.18)"
            : `0 44px 100px rgba(2, 6, 23, 0.82), 0 0 56px ${accent}33`,
          transform: `rotateX(${interpolate(enter, [0, 1], [22, 4]).toFixed(2)}deg) rotateY(${interpolate(enter, [0, 1], [-24, -3]).toFixed(2)}deg) translateY(${interpolate(enter, [0, 1], [60, 0]).toFixed(1)}px)`,
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div
          style={{
            height: chromeHeight,
            padding: "0 18px",
            display: "flex",
            alignItems: "center",
            gap: 10,
            background: isLight ? "rgba(241,245,249,0.95)" : "rgba(30,41,59,0.92)",
            borderBottom: `1px solid ${isLight ? "rgba(15,23,42,0.08)" : "rgba(148,163,184,0.2)"}`,
          }}
        >
          <span style={{ width: 13, height: 13, borderRadius: 99, background: "#EF4444" }} />
          <span style={{ width: 13, height: 13, borderRadius: 99, background: "#F59E0B" }} />
          <span style={{ width: 13, height: 13, borderRadius: 99, background: "#10B981" }} />
          <div
            style={{
              marginLeft: 14,
              height: 24,
              flex: 1,
              maxWidth: 340,
              borderRadius: 8,
              background: isLight ? "rgba(15,23,42,0.07)" : "rgba(15,23,42,0.65)",
            }}
          />
        </div>

        <div
          style={{
            flex: 1,
            position: "relative",
            overflow: "hidden",
            background: isLight ? "#E2E8F0" : "#0F172A",
            padding: 8,
            boxSizing: "border-box",
          }}
        >
          {imgUrl ? (
            <img
              src={imgUrl}
              alt="product-ui"
              style={{
                width: "100%",
                height: "100%",
                objectFit: "contain",
                borderRadius: 12,
                display: "block",
              }}
            />
          ) : (
            <div
              style={{
                width: "100%",
                height: "100%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                background: `linear-gradient(135deg, #1E293B 0%, ${accent}33 100%)`,
                color: "#E2E8F0",
                fontSize: 30,
                fontWeight: 700,
              }}
            >
              3D Glass UI Stage
            </div>
          )}

          {/* 强双道动态掠光（Rim Light Sweep） */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              background: `linear-gradient(112deg, transparent ${sweepPos - 26}%, rgba(255,255,255,0.42) ${sweepPos}%, rgba(56,189,248,0.22) ${sweepPos + 10}%, transparent ${sweepPos + 28}%)`,
              pointerEvents: "none",
            }}
          />
        </div>
      </div>

      {/* 底部：动态功能标签卡片组（竖屏堆叠拉满 65%~75% 有效视觉高度） */}
      <div
        style={{
          width: cardW,
          display: "flex",
          gap: 18,
          justifyContent: "space-between",
        }}
      >
        {featureCards.map((fc, idx) => {
          const cardPop = spring({
            frame: Math.max(0, frame - (10 + idx * 5)),
            fps,
            config: { damping: 15, stiffness: 110, mass: 0.9 },
          });
          return (
            <div
              key={`${fc.title}-${idx}`}
              style={{
                flex: 1,
                padding: "22px 24px",
                borderRadius: 20,
                background: isLight ? "rgba(255,255,255,0.84)" : "rgba(15, 23, 42, 0.78)",
                border: `1.5px solid ${accent}50`,
                boxShadow: "0 18px 40px rgba(2, 6, 23, 0.42)",
                transform: `translateY(${interpolate(cardPop, [0, 1], [38, 0]).toFixed(1)}px)`,
                opacity: interpolate(cardPop, [0, 0.45, 1], [0, 0.85, 1]),
              }}
            >
              <div style={{ fontSize: 26, fontWeight: 800, color: isLight ? "#0F172A" : "#FFFFFF" }}>
                {fc.title}
              </div>
              <div style={{ marginTop: 8, fontSize: 20, fontWeight: 500, color: isLight ? "#475569" : accent }}>
                {fc.desc}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// 3. device_mockup_float: 悬浮立体设备框 + 卖点角标 + 底部功能标签
// ---------------------------------------------------------------------------
export const DeviceMockupFloatStage: React.FC<StageContainerRenderProps> = ({
  motionSpec,
  isLight,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const accent = getAccent(motionSpec);
  const headline = getHeadline(motionSpec);
  const subtext = getSubtext(motionSpec);
  const badge = getBadgeText(motionSpec, "FLAGSHIP EXPERIENCE");
  const imgUrl = motionSpec.props?.screenshot_data_url;

  const lift = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 88, mass: 1.05 },
  });
  const floatY = Math.sin((frame / fps) * 2.1) * 10;
  const devW = Math.min(width * 0.72, 620);
  const devH = Math.min(height * 0.56, 980);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: 32,
        padding: "8% 5%",
        boxSizing: "border-box",
      }}
    >
      <TopBadgePill text={badge} accent={accent} isLight={isLight} />

      <div
        style={{
          width: devW,
          height: devH,
          borderRadius: 46,
          padding: 14,
          background: "linear-gradient(145deg, #334155 0%, #0F172A 100%)",
          boxShadow: `0 48px 100px rgba(2,6,23,0.72), 0 0 0 2px ${accent}66`,
          transform: `translateY(${(interpolate(lift, [0, 1], [80, 0]) + floatY).toFixed(1)}px) rotateY(${interpolate(lift, [0, 1], [22, -6]).toFixed(2)}deg) rotateX(${interpolate(lift, [0, 1], [14, 4]).toFixed(2)}deg)`,
          overflow: "hidden",
          position: "relative",
        }}
      >
        <div
          style={{
            width: "100%",
            height: "100%",
            borderRadius: 34,
            overflow: "hidden",
            background: "#0F172A",
            padding: 8,
            boxSizing: "border-box",
          }}
        >
          {imgUrl ? (
            <img
              src={imgUrl}
              alt="device-screen"
              style={{ width: "100%", height: "100%", objectFit: "contain", borderRadius: 24, display: "block" }}
            />
          ) : (
            <div
              style={{
                width: "100%",
                height: "100%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#F8FAFC",
                fontSize: 34,
                fontWeight: 800,
                textAlign: "center",
                padding: 24,
              }}
            >
              {headline}
            </div>
          )}
        </div>
      </div>

      <div style={{ textAlign: "center" }}>
        <div
          style={{
            fontSize: Math.round(Math.min(width, height) * 0.056),
            fontWeight: 900,
            color: isLight ? "#0F172A" : "#FFFFFF",
          }}
        >
          {headline}
        </div>
        {subtext ? (
          <div style={{ marginTop: 10, fontSize: 24, color: isLight ? "#475569" : "#CBD5E1" }}>
            {subtext}
          </div>
        ) : null}
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// 4. macro_magnifier: 微距交互舞台 + 2.2x 放大镜 + 底部实时状态反馈卡片
// ---------------------------------------------------------------------------
export const MacroMagnifierStage: React.FC<StageContainerRenderProps> = ({
  motionSpec,
  isLight,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();
  const accent = getAccent(motionSpec);
  const headline = getHeadline(motionSpec);
  const subtext = getSubtext(motionSpec);
  const badge = getBadgeText(motionSpec, "MACRO INTERACTION");
  const imgUrl = motionSpec.props?.screenshot_data_url;

  const focusX = Number(motionSpec.props?.focus_x ?? 0.54);
  const focusY = Number(motionSpec.props?.focus_y ?? 0.5);

  const clickFrame = Math.max(8, Math.floor(durationInFrames * 0.42));
  const cursorMove = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 105, mass: 0.9 },
  });
  const clickPulse = spring({
    frame: Math.max(0, frame - clickFrame),
    fps,
    config: { damping: 12, stiffness: 160, mass: 0.7 },
  });
  const loupePop = spring({
    frame: Math.max(0, frame - (clickFrame + 2)),
    fps,
    config: { damping: 15, stiffness: 120, mass: 0.85 },
  });

  const isPortrait = height > width;
  const minDim = Math.min(width, height);
  const stageW = isPortrait ? width * 0.91 : width * 0.78;
  const stageH = isPortrait ? Math.round(stageW * 0.62) : Math.round(height * 0.58);
  const targetX = stageW * focusX;
  const targetY = stageH * focusY;
  const curX = interpolate(cursorMove, [0, 1], [stageW * 0.16, targetX]);
  const curY = interpolate(cursorMove, [0, 1], [stageH * 0.84, targetY]);

  const loupeSize = Math.round(minDim * 0.36);
  const rippleRadius = interpolate(clickPulse, [0, 1], [10, 86]);
  const rippleOpacity = frame >= clickFrame ? interpolate(clickPulse, [0, 1], [0.95, 0]) : 0;
  const clicked = frame >= clickFrame;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: isPortrait ? 34 : 20,
        padding: isPortrait ? "9% 4.5%" : "4%",
        boxSizing: "border-box",
      }}
    >
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 14, textAlign: "center" }}>
        <TopBadgePill text={badge} accent={accent} isLight={isLight} />
        <div
          style={{
            fontSize: Math.round(minDim * 0.06),
            fontWeight: 900,
            letterSpacing: "-0.025em",
            color: isLight ? "#0F172A" : "#FFFFFF",
          }}
        >
          {headline}
        </div>
      </div>

      <div
        style={{
          width: stageW,
          height: stageH,
          borderRadius: 26,
          overflow: "hidden",
          position: "relative",
          border: `2px solid ${accent}66`,
          boxShadow: `0 36px 90px rgba(2,6,23,0.75), 0 0 42px ${accent}28`,
          background: "#0F172A",
          padding: 8,
          boxSizing: "border-box",
        }}
      >
        {imgUrl ? (
          <img
            src={imgUrl}
            alt="macro-ui"
            style={{ width: "100%", height: "100%", objectFit: "contain", borderRadius: 16, display: "block" }}
          />
        ) : (
          <div
            style={{
              width: "100%",
              height: "100%",
              background: "linear-gradient(135deg, #1E293B 0%, #334155 100%)",
            }}
          />
        )}

        {/* 2.2x 景深放大镜框 */}
        <div
          style={{
            position: "absolute",
            left: targetX - loupeSize / 2,
            top: targetY - loupeSize / 2,
            width: loupeSize,
            height: loupeSize,
            borderRadius: "50%",
            overflow: "hidden",
            border: `4px solid ${accent}`,
            boxShadow: `0 24px 64px rgba(0,0,0,0.72), 0 0 44px ${accent}77`,
            transform: `scale(${interpolate(loupePop, [0, 1], [0.01, 1]).toFixed(3)})`,
            opacity: clicked ? 1 : 0,
            background: "#0F172A",
          }}
        >
          {imgUrl ? (
            <img
              src={imgUrl}
              alt="magnified"
              style={{
                width: stageW * 2.2,
                height: stageH * 2.2,
                objectFit: "contain",
                transform: `translate(${-(targetX * 2.2 - loupeSize / 2)}px, ${-(targetY * 2.2 - loupeSize / 2)}px)`,
              }}
            />
          ) : null}
        </div>

        {/* 双层点击波纹 */}
        <div
          style={{
            position: "absolute",
            left: targetX - rippleRadius,
            top: targetY - rippleRadius,
            width: rippleRadius * 2,
            height: rippleRadius * 2,
            borderRadius: "50%",
            border: `3.5px solid ${accent}`,
            opacity: rippleOpacity,
            pointerEvents: "none",
          }}
        />

        {/* 物理弹簧虚拟光标 */}
        <svg
          width={46}
          height={46}
          viewBox="0 0 32 32"
          style={{
            position: "absolute",
            left: curX - 6,
            top: curY - 4,
            filter: "drop-shadow(0 8px 14px rgba(0,0,0,0.65))",
            transform: `scale(${clicked && frame < clickFrame + 4 ? 0.84 : 1})`,
          }}
        >
          <path
            d="M4 3 L26 14 L16 17 L13 27 Z"
            fill="#FFFFFF"
            stroke="#0F172A"
            strokeWidth="2.2"
            strokeLinejoin="round"
          />
        </svg>
      </div>

      {/* 底部实时交互状态卡片 */}
      <div
        style={{
          width: stageW,
          padding: "24px 28px",
          borderRadius: 22,
          background: isLight ? "rgba(255,255,255,0.85)" : "rgba(15, 23, 42, 0.82)",
          border: `1.5px solid ${clicked ? accent : `${accent}44`}`,
          boxShadow: clicked ? `0 18px 46px ${accent}33` : "0 14px 36px rgba(2,6,23,0.4)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div>
          <div style={{ fontSize: 24, fontWeight: 800, color: isLight ? "#0F172A" : "#FFFFFF" }}>
            {clicked ? "2.2x 微距聚焦已锁定" : "正在定位核心交互区"}
          </div>
          <div style={{ marginTop: 6, fontSize: 19, color: isLight ? "#475569" : "#94A3B8" }}>
            {subtext || "弹簧物理轨迹 · 关键细节一览无余"}
          </div>
        </div>
        <div
          style={{
            padding: "10px 20px",
            borderRadius: 999,
            background: clicked ? accent : "rgba(148,163,184,0.2)",
            color: clicked ? "#0F172A" : "#CBD5E1",
            fontSize: 20,
            fontWeight: 800,
          }}
        >
          {clicked ? "ACTIVE" : "TRACKING"}
        </div>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// 5. kinetic_headline: 双层旋转几何光环 + 背光光晕 + 发光数据卡片 + CTA 胶囊
// ---------------------------------------------------------------------------
export const KineticHeadlineStage: React.FC<StageContainerRenderProps> = ({
  motionSpec,
  isLight,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const accent = getAccent(motionSpec);
  const headline = getHeadline(motionSpec);
  const subtext = getSubtext(motionSpec);
  const badge = getBadgeText(motionSpec, "READY TO LAUNCH");
  const metricValue = motionSpec.props?.metric_value;
  const metricSuffix = String(motionSpec.props?.metric_suffix || "");
  const metricLabel = String(motionSpec.props?.metric_label || "");

  const words = headline.includes(" ") ? headline.split(/\s+/) : [headline];
  const metricSpring = spring({
    frame: Math.max(0, frame - 5),
    fps,
    config: { damping: 16, stiffness: 85, mass: 1.0 },
  });
  const minDim = Math.min(width, height);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "9% 7%",
        boxSizing: "border-box",
        textAlign: "center",
        gap: 32,
      }}
    >
      {/* 背部双层反向旋转几何光环 + 背光光晕 */}
      <svg
        width={width}
        height={height}
        style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
      >
        <defs>
          <radialGradient id="vew-outro-halo" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={accent} stopOpacity={0.34} />
            <stop offset="65%" stopColor="#818CF8" stopOpacity={0.12} />
            <stop offset="100%" stopColor={accent} stopOpacity={0} />
          </radialGradient>
        </defs>
        <circle cx={width * 0.5} cy={height * 0.5} r={minDim * 0.44} fill="url(#vew-outro-halo)" />
        <circle
          cx={width * 0.5}
          cy={height * 0.5}
          r={minDim * 0.42}
          fill="none"
          stroke={accent}
          strokeOpacity={0.35}
          strokeWidth={2}
          strokeDasharray="18 14"
          transform={`rotate(${(frame * 0.9).toFixed(1)} ${width * 0.5} ${height * 0.5})`}
        />
        <circle
          cx={width * 0.5}
          cy={height * 0.5}
          r={minDim * 0.34}
          fill="none"
          stroke="#A5B4FC"
          strokeOpacity={0.32}
          strokeWidth={1.8}
          strokeDasharray="8 12"
          transform={`rotate(${(-frame * 1.3).toFixed(1)} ${width * 0.5} ${height * 0.5})`}
        />
      </svg>

      <div style={{ position: "relative", zIndex: 2 }}>
        <TopBadgePill text={badge} accent={accent} isLight={isLight} />
      </div>

      {/* 发光数据卡片边框 */}
      {typeof metricValue === "number" ? (
        <div
          style={{
            position: "relative",
            zIndex: 2,
            padding: "30px 56px",
            borderRadius: 28,
            background: isLight ? "rgba(255,255,255,0.86)" : "rgba(15, 23, 42, 0.78)",
            border: `2px solid ${accent}88`,
            boxShadow: `0 28px 70px rgba(2,6,23,0.55), 0 0 42px ${accent}33`,
            transform: `scale(${interpolate(metricSpring, [0, 1], [0.82, 1]).toFixed(3)})`,
          }}
        >
          <div
            style={{
              fontSize: Math.round(minDim * 0.15),
              fontWeight: 900,
              color: accent,
              lineHeight: 1.0,
              textShadow: `0 10px 36px ${accent}55`,
            }}
          >
            {Math.round(interpolate(metricSpring, [0, 1], [0, metricValue]))}
            {metricSuffix}
          </div>
          {metricLabel ? (
            <div style={{ fontSize: Math.round(minDim * 0.032), fontWeight: 700, color: isLight ? "#334155" : "#E2E8F0", marginTop: 12 }}>
              {metricLabel}
            </div>
          ) : null}
        </div>
      ) : null}

      <div
        style={{
          position: "relative",
          zIndex: 2,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "12px 18px",
        }}
      >
        {words.map((word, idx) => {
          const p = spring({
            frame: Math.max(0, frame - idx * 4),
            fps,
            config: { damping: 15, stiffness: 130, mass: 0.8 },
          });
          const highlight = idx === words.length - 1;
          return (
            <span key={`${word}-${idx}`} style={{ display: "inline-block", overflow: "hidden", padding: "4px 6px" }}>
              <span
                style={{
                  display: "inline-block",
                  fontSize: Math.round(minDim * 0.086),
                  fontWeight: 900,
                  letterSpacing: "-0.025em",
                  color: highlight ? accent : isLight ? "#0F172A" : "#FFFFFF",
                  transform: `translateY(${interpolate(p, [0, 1], [72, 0]).toFixed(1)}px)`,
                  opacity: interpolate(p, [0, 0.35, 1], [0, 0.85, 1]),
                }}
              >
                {word}
              </span>
            </span>
          );
        })}
      </div>

      {subtext ? (
        <div
          style={{
            position: "relative",
            zIndex: 2,
            fontSize: Math.round(minDim * 0.032),
            fontWeight: 500,
            color: isLight ? "#475569" : "#CBD5E1",
            maxWidth: "88%",
          }}
        >
          {subtext}
        </div>
      ) : null}

      {/* 底部行动呼吁胶囊 */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          padding: "16px 38px",
          borderRadius: 999,
          background: accent,
          color: "#0F172A",
          fontSize: 24,
          fontWeight: 900,
          letterSpacing: "0.04em",
          boxShadow: `0 16px 42px ${accent}55`,
          transform: `scale(${interpolate(metricSpring, [0, 1], [0.88, 1]).toFixed(3)})`,
        }}
      >
        {String(motionSpec.props?.cta_text || "立即体验 · 零门槛开启")}
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// 统一路由分发器
// ---------------------------------------------------------------------------
export const StageContainerRouter: React.FC<StageContainerRenderProps> = ({
  motionSpec,
  isLight,
}) => {
  const container = String(motionSpec.stage_container || "kinetic_headline").toLowerCase();
  if (container === "particle_metaphor") {
    return <ParticleMetaphorStage motionSpec={motionSpec} isLight={isLight} />;
  }
  if (container === "glass_browser_3d") {
    return <GlassBrowser3DStage motionSpec={motionSpec} isLight={isLight} />;
  }
  if (container === "device_mockup_float") {
    return <DeviceMockupFloatStage motionSpec={motionSpec} isLight={isLight} />;
  }
  if (container === "macro_magnifier") {
    return <MacroMagnifierStage motionSpec={motionSpec} isLight={isLight} />;
  }
  return <KineticHeadlineStage motionSpec={motionSpec} isLight={isLight} />;
};
