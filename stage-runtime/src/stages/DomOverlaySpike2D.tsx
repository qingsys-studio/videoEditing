import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "../../bridge/remotion-shim";

export const DomOverlaySpike2D: React.FC<{ title: string; subtitle: string }> = ({ title, subtitle }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const cardEnter = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 130, overshootClamping: true },
  });
  const dashOffset = interpolate(frame, [0, fps], [360, 0], { extrapolateRight: "clamp" });
  const timeSec = (frame / fps).toFixed(3);

  return (
    <AbsoluteFill style={{ pointerEvents: "none", justifyContent: "space-between", padding: "48px 64px", boxSizing: "border-box" }}>
      {/* 顶部栏：玻璃态卡片 + bt709 色彩基准条 */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div
          style={{
            background: "rgba(15, 23, 42, 0.72)",
            backdropFilter: "blur(14px)",
            border: "1px solid rgba(56, 189, 248, 0.45)",
            borderRadius: 18,
            padding: "20px 28px",
            transform: `translateY(${interpolate(cardEnter, [0, 1], [-24, 0])}px)`,
            opacity: cardEnter,
            boxShadow: "0 18px 48px rgba(0, 0, 0, 0.45)",
          }}
        >
          <div style={{ fontSize: 16, letterSpacing: 2, color: "#38bdf8", fontWeight: 700 }}>
            CLIPFORGE STAGE RUNTIME · PHASE B0 SPIKE
          </div>
          <div style={{ fontSize: 42, fontWeight: 800, color: "#ffffff", marginTop: 6 }}>{title}</div>
          <div style={{ fontSize: 18, color: "#cbd5e1", marginTop: 6 }}>
            Frame #{String(frame).padStart(4, "0")} · t = {timeSec}s · WebGL + DOM/CSS/SVG 完整合成层
          </div>
        </div>

        {/* 右上角 bt709 色彩校准与锐利度验证卡片 */}
        <div
          style={{
            background: "rgba(15, 23, 42, 0.8)",
            border: "1px solid rgba(148, 163, 184, 0.35)",
            borderRadius: 14,
            padding: "14px 18px",
            color: "#f8fafc",
            fontSize: 14,
          }}
        >
          <div style={{ marginBottom: 8, fontWeight: 600 }}>BT.709 色彩与锐利度基准</div>
          <div style={{ display: "flex", gap: 8 }}>
            {["#ffffff", "#38bdf8", "#34d399", "#f59e0b", "#fb7185", "#0f172a"].map((hex) => (
              <div
                key={hex}
                style={{
                  width: 28,
                  height: 28,
                  borderRadius: 6,
                  background: hex,
                  border: "1px solid rgba(255,255,255,0.4)",
                }}
              />
            ))}
          </div>
        </div>
      </div>

      {/* 中部 SVG 贝塞尔连线生长动画 */}
      <svg width="100%" height="140" viewBox="0 0 1792 140" style={{ overflow: "visible" }}>
        <path
          d="M 120 70 C 480 10, 820 130, 1280 65 S 1580 40, 1672 70"
          fill="none"
          stroke="#38bdf8"
          strokeWidth="4"
          strokeDasharray="360"
          strokeDashoffset={dashOffset}
          strokeLinecap="round"
        />
        <circle cx="120" cy="70" r="8" fill="#34d399" />
        <circle cx="1672" cy="70" r="8" fill="#f59e0b" />
      </svg>

      {/* 底部 1080P 锐利字幕条 */}
      <div style={{ display: "flex", justifyContent: "center" }}>
        <div
          style={{
            background: "rgba(11, 15, 23, 0.84)",
            border: "1px solid rgba(255, 255, 255, 0.22)",
            borderRadius: 999,
            padding: "14px 36px",
            color: "#ffffff",
            fontSize: 32,
            fontWeight: 700,
            letterSpacing: 1,
            boxShadow: "0 12px 32px rgba(0,0,0,0.45)",
          }}
        >
          {subtitle}
        </div>
      </div>
    </AbsoluteFill>
  );
};
