/**
 * 方向 B：2.5D 截图破屏弹出 + 拟真交互巡航（UiPopout25D）
 * 彻底治好“普通截图平铺不动”的问题：
 * - 整张产品截图置入 2.5D 电影透视舞台（带倾斜进场、缓慢呼吸推镜、玻璃镜面斜向高光扫掠）；
 * - 拟真鼠标光标沿贝塞尔弹簧轨迹飞入核心交互区，触发脉冲点击波纹；
 * - 点击瞬间：底层截图平滑压暗后退，核心功能区沿 Z 轴向前“破屏浮出”1.48x 清晰立体浮窗，
 *   叠加电影级投影、微距数据引线与 100% 像素级锐利局部画面！
 */

import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "./layoutVariants.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "./types.js";

export const UiPopout25D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "破屏交互 · 细节跃然眼前");
  const subline = String(props.subline || "2.5D UI POP-OUT · MICRO FOCUS");
  const calloutTitle = String(props.callout_title || "核心功能特写 · 1.5x HD");
  const calloutDetail = String(props.callout_detail || "像素级清晰放大 + Z 轴立体悬浮");
  const focusX = Math.max(0.22, Math.min(0.78, Number(props.focus_x ?? 0.54)));
  const focusY = Math.max(0.24, Math.min(0.72, Number(props.focus_y ?? 0.48)));
  const urls = extractScreenshotUrls(spec);
  const imgUrl = urls[0] || "";

  const beatPulse = computeBeatPulse(frame, fps, spec);

  // 阶段 1 (0..18f)：主舞台 2.5D 透视旋入；阶段 2 (12..28f)：光标飞入点击；阶段 3 (24f+)：核心模块沿 Z 轴破屏弹出
  const stageIn = spring({ frame, fps, config: { damping: 16, stiffness: 95 } });
  const clickFrame = 24;
  const cursorP = spring({ frame: Math.max(0, frame - 8), fps, config: { damping: 14, stiffness: 105 } });
  const popOut = spring({ frame: Math.max(0, frame - clickFrame), fps, config: { damping: 13, stiffness: 130 } });

  const rotY = interpolate(stageIn, [0, 1], [-14, -5]) + interpolate(popOut, [0, 1], [0, 3]);
  const rotX = interpolate(stageIn, [0, 1], [10, 4]);
  const baseScale = interpolate(stageIn, [0, 1], [0.88, 1]) * interpolate(popOut, [0, 1], [1, 0.94]);

  const stageW = Math.round(width * 0.78);
  const stageH = Math.round(height * 0.62);
  const stageLeft = Math.round((width - stageW) / 2);
  const stageTop = Math.round(height * 0.16);

  // 光标起止坐标
  const targetPx = stageLeft + stageW * focusX;
  const targetPy = stageTop + stageH * focusY;
  const curX = interpolate(cursorP, [0, 1], [width * 0.86, targetPx]);
  const curY = interpolate(cursorP, [0, 1], [height * 0.76, targetPy]);
  const rippleProg = frame >= clickFrame ? Math.min(1, (frame - clickFrame) / 18) : 0;

  // 镜面玻璃斜向高光扫掠
  const sheenX = interpolate(frame, [6, 55], [-stageW * 0.6, stageW * 1.4], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // Z 轴破屏弹出特写卡片尺寸
  const popW = Math.round(stageW * 0.44);
  const popH = Math.round(stageH * 0.54);
  const zoomFactor = 1.52;
  const popLeft = Math.max(40, Math.min(width - popW - 40, Math.round(targetPx - popW * 0.42)));
  const popTop = Math.max(height * 0.15, Math.min(height * 0.74 - popH, Math.round(targetPy - popH * 0.48)));

  return (
    <AbsoluteFill
      style={{
        overflow: "hidden",
        fontFamily: FONT_SANS,
        background: "radial-gradient(circle at 30% 25%, #162238 0%, #0C1324 52%, #070B14 100%)",
      }}
    >
      {/* 极克制影棚柔光晕（替代杂乱旧镭射底，突出产品本体高级感） */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse 60% 45% at 50% 45%, rgba(56,189,248,0.16) 0%, transparent 68%), " +
            "radial-gradient(ellipse 40% 35% at 80% 80%, rgba(129,140,248,0.12) 0%, transparent 70%)",
          opacity: 0.85 + beatPulse * 0.2,
          pointerEvents: "none",
        }}
      />

      {/* 仅当显式开启 ppt_header 时才渲染顶部栏目标题与胶囊徽章（电影模式默认去 PPT 化） */}
      {Boolean((spec.motion_spec?.props as Record<string, unknown> | undefined)?.ppt_header === true) && (
        <div
          style={{
            position: "absolute",
            top: height * 0.04,
            left: width * 0.06,
            right: width * 0.06,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            zIndex: 10,
          }}
        >
          <div>
            <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#38BDF8", letterSpacing: 2.5, fontWeight: 700 }}>{subline}</div>
            <div style={{ fontSize: Math.round(height * 0.04), fontWeight: 900, color: "#F8FAFC", marginTop: 2 }}>{headline}</div>
          </div>
          <div
            style={{
              padding: "6px 14px",
              borderRadius: 999,
              background: "rgba(15,23,42,0.7)",
              border: "1px solid rgba(56,189,248,0.45)",
              color: "#7DD3FC",
              fontFamily: FONT_MONO,
              fontSize: 12,
              fontWeight: 700,
            }}
          >
            2.5D DEPTH POP-OUT
          </div>
        </div>
      )}

      {/* 底层 2.5D 透视产品屏幕（弹出时平滑后退并压暗非重点区） */}
      <div
        style={{
          position: "absolute",
          left: stageLeft,
          top: stageTop,
          width: stageW,
          height: stageH,
          perspective: 1400,
          zIndex: 4,
        }}
      >
        <div
          style={{
            width: "100%",
            height: "100%",
            borderRadius: 18,
            overflow: "hidden",
            position: "relative",
            background: "#0B1120",
            border: "2px solid rgba(148,163,184,0.35)",
            boxShadow: "0 36px 90px rgba(0,0,0,0.72), 0 0 0 1px rgba(255,255,255,0.08)",
            transform: `rotateY(${rotY}deg) rotateX(${rotX}deg) scale(${baseScale})`,
            transformStyle: "preserve-3d",
            opacity: stageIn,
          }}
        >
          {imgUrl ? (
            <img
              src={imgUrl}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                filter: `brightness(${interpolate(popOut, [0, 1], [1, 0.42])})`,
              }}
            />
          ) : null}

          {/* 镜面玻璃斜向高光扫掠 */}
          <div
            style={{
              position: "absolute",
              top: -stageH * 0.3,
              left: sheenX,
              width: stageW * 0.24,
              height: stageH * 1.6,
              transform: "skewX(-24deg)",
              background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.22), transparent)",
              pointerEvents: "none",
            }}
          />
        </div>
      </div>

      {/* Z 轴破屏浮出的 1.5x 高清核心功能卡片（100% 像素级锐利） */}
      {imgUrl && popOut > 0.02 ? (
        <div
          style={{
            position: "absolute",
            left: popLeft,
            top: popTop,
            width: popW,
            height: popH,
            borderRadius: 16,
            padding: 3,
            background: "linear-gradient(135deg, #38BDF8, #C084FC, #34D399)",
            boxShadow: `0 ${26 + popOut * 28}px ${70 + popOut * 30}px rgba(0,0,0,0.85), 0 0 36px rgba(56,189,248,0.45)`,
            transform: `scale(${interpolate(popOut, [0, 1], [0.58, 1.04])}) translateY(${interpolate(popOut, [0, 1], [24, -10])}px)`,
            opacity: popOut,
            zIndex: 12,
          }}
        >
          <div style={{ width: "100%", height: "100%", borderRadius: 13, overflow: "hidden", position: "relative", background: "#090E1B" }}>
            <img
              src={imgUrl}
              style={{
                position: "absolute",
                width: stageW * zoomFactor,
                height: stageH * zoomFactor,
                left: -(stageW * focusX * zoomFactor - popW / 2),
                top: -(stageH * focusY * zoomFactor - popH / 2),
                objectFit: "cover",
                maxWidth: "none",
              }}
            />
            {/* 顶部悬浮说明角标 */}
            <div
              style={{
                position: "absolute",
                left: 14,
                bottom: 14,
                padding: "8px 14px",
                borderRadius: 10,
                background: "rgba(9,14,27,0.86)",
                border: "1px solid rgba(56,189,248,0.55)",
                backdropFilter: "blur(6px)",
              }}
            >
              <div style={{ fontSize: 15, fontWeight: 800, color: "#F8FAFC" }}>{calloutTitle}</div>
              <div style={{ fontSize: 12, color: "#7DD3FC", marginTop: 2 }}>{calloutDetail}</div>
            </div>
          </div>
        </div>
      ) : null}

      {/* 点击脉冲波纹 + 拟真物理光标 */}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 18 }}>
        {rippleProg > 0 && rippleProg < 1 ? (
          <g>
            <circle cx={targetPx} cy={targetPy} r={12 + rippleProg * 86} fill="none" stroke="#38BDF8" strokeWidth={4 * (1 - rippleProg)} strokeOpacity={1 - rippleProg} />
            <circle cx={targetPx} cy={targetPy} r={6 + rippleProg * 52} fill="none" stroke="#BEF264" strokeWidth={3 * (1 - rippleProg)} strokeOpacity={1 - rippleProg} />
          </g>
        ) : null}
        <g transform={`translate(${curX.toFixed(1)},${curY.toFixed(1)}) scale(${frame >= clickFrame && frame < clickFrame + 6 ? 0.84 : 1.15})`}>
          <path d="M 0 0 L 0 28 L 8 21 L 14 33 L 19 30 L 13 19 L 23 19 Z" fill="#FFFFFF" stroke="#090E1B" strokeWidth={2.5} strokeLinejoin="round" />
        </g>
      </svg>
    </AbsoluteFill>
  );
};
