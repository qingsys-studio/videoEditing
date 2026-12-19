/**
 * GreatCircleGlobe3D（great_circle_globe_3d · GLSL 大气层菲涅尔 + 工业级暗金航线升级版）：
 * 运行在 IndustrialStudioRig3D 统一工业底座之上：
 * 1. 自定义 GLSL 程序化地球着色器（深海暗蓝 + 细腻大陆轮廓浮雕 + 球体边缘幽蓝大气层 Fresnel 辉光）；
 * 2. 极细渐变发光琥珀金大圆航线 + 彗星光晕核（彻底取代粗黄管子）；
 * 3. 60-30-10 极简克制衬线大字与宽字距地标排版。
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_MONO, FONT_SANS, FONT_SERIF, type ParadigmSceneProps } from "../paradigms/types.js";
import { IndustrialStudioRig3D } from "../../core/graphics/IndustrialStudioRig3D.js";

const EARTH_VERT = `
  varying vec3 vNormal;
  varying vec3 vWorldPos;
  varying vec2 vUv;
  void main() {
    vUv = uv;
    vNormal = normalize(normalMatrix * normal);
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldPos = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const EARTH_FRAG = `
  varying vec3 vNormal;
  varying vec3 vWorldPos;
  varying vec2 vUv;
  uniform float uTime;

  float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }
  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
      mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x),
      f.y
    );
  }
  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
      v += a * noise(p);
      p *= 2.08;
      a *= 0.5;
    }
    return v;
  }

  void main() {
    vec2 p = vUv * vec2(10.0, 5.5) + vec2(uTime * 0.03, 0.0);
    float cont = fbm(p);
    float land = smoothstep(0.51, 0.61, cont);
    float coast = smoothstep(0.49, 0.52, cont) * (1.0 - smoothstep(0.54, 0.58, cont));

    vec3 oceanCol = vec3(0.025, 0.055, 0.115);
    vec3 landCol = vec3(0.11, 0.16, 0.24);
    vec3 col = mix(oceanCol, landCol, land);
    col += vec3(0.18, 0.28, 0.42) * coast * 0.65;

    // 柔和顶部方向照明 + 边缘大气层 Fresnel 幽蓝辉光
    vec3 lightDir = normalize(vec3(0.35, 0.85, 0.55));
    float diff = max(dot(vNormal, lightDir), 0.0);
    col *= (0.45 + 0.75 * diff);

    vec3 viewDir = normalize(cameraPosition - vWorldPos);
    float fresnel = pow(1.0 - max(dot(normalize(vNormal), viewDir), 0.0), 3.2);
    col += vec3(0.24, 0.48, 0.82) * fresnel * 0.95;

    gl_FragColor = vec4(col, 1.0);
  }
`;

export const GreatCircleGlobe3D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, durationInFrames } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;

  const prog = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const topLabel = String(p.kicker || "GREAT CIRCLE · 大圆航线");
  const metricValue = String(p.metric || "5,429");
  const metricUnit = String(p.unit || "km");
  const originCode = String(p.origin || "LAX");
  const destCode = String(p.destination || "HGH");
  const regionEn = String(p.region_en || "P A C I F I C   O C E A N");
  const regionZh = String(p.region_zh || "太 平 洋");
  const accent = String(p.accent_color || "#e5a952");

  const arcPoints = useMemo(() => {
    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(-2.35, -0.58, 1.32),
      new THREE.Vector3(0.0, 1.05, 2.38),
      new THREE.Vector3(2.4, -0.48, 1.25),
    );
    return curve.getPoints(90);
  }, []);

  const visibleCount = Math.max(2, Math.floor(prog * arcPoints.length));
  const headPos = arcPoints[Math.min(arcPoints.length - 1, visibleCount - 1)];

  // 极细高雅大圆航线管（radius 0.008 彻底告别粗黄管子）
  const tubeGeom = useMemo(() => {
    const pts = arcPoints.slice(0, Math.max(2, visibleCount));
    const subCurve = new THREE.CatmullRomCurve3(pts);
    return new THREE.TubeGeometry(subCurve, Math.max(12, pts.length), 0.0085, 8, false);
  }, [arcPoints, visibleCount]);

  const earthUniforms = useMemo(() => ({ uTime: { value: prog * 2.0 } }), [prog]);

  return (
    <AbsoluteFill style={{ fontFamily: FONT_SANS, overflow: "hidden" }}>
      <IndustrialStudioRig3D
        width={width}
        height={height}
        cameraPosition={[0, 0.85, 5.4]}
        cameraFov={38}
        bgColor="#060913"
        backdropGradient="radial-gradient(ellipse 80% 60% at 50% 72%, #13213c 0%, #070b15 58%, #04060c 100%)"
        envPreset="hdri_night"
        envIntensity={0.55}
        accentColor={accent}
        showContactShadows={false}
        bloomThreshold={0.93}
        bloomIntensity={0.4}
      >
        {/* GLSL 大陆轮廓 + 菲涅尔大气辉光 3D 地球 */}
        <group position={[0, -3.52, -0.6]} rotation={[0.16, prog * 0.18 - 0.08, 0]}>
          <mesh>
            <sphereGeometry args={[3.9, 96, 64]} />
            <shaderMaterial vertexShader={EARTH_VERT} fragmentShader={EARTH_FRAG} uniforms={earthUniforms} />
          </mesh>
          {/* 外层柔和大气层晕环 */}
          <mesh>
            <sphereGeometry args={[3.96, 64, 48]} />
            <meshBasicMaterial color="#3b82f6" transparent opacity={0.07} side={THREE.BackSide} />
          </mesh>
        </group>

        {/* 极细琥珀金大圆航线 + 柔和彗星光晕核 */}
        <mesh geometry={tubeGeom}>
          <meshBasicMaterial color={accent} toneMapped={false} />
        </mesh>
        <mesh position={[headPos.x, headPos.y, headPos.z]}>
          <sphereGeometry args={[0.028, 16, 16]} />
          <meshBasicMaterial color="#fffbeb" toneMapped={false} />
        </mesh>
        <mesh position={[headPos.x, headPos.y, headPos.z]}>
          <sphereGeometry args={[0.075, 16, 16]} />
          <meshBasicMaterial color={accent} transparent opacity={0.28} />
        </mesh>
      </IndustrialStudioRig3D>

      {/* 极简克制顶部排版 */}
      <div
        style={{
          position: "absolute",
          top: Math.round(height * 0.085),
          left: 0,
          right: 0,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          pointerEvents: "none",
        }}
      >
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, letterSpacing: 4, color: "rgba(203,213,225,0.72)" }}>
          {topLabel}
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginTop: 8 }}>
          <span style={{ fontFamily: FONT_SERIF, fontSize: Math.round(height * 0.095), fontWeight: 700, color: "#f8fafc", letterSpacing: 2 }}>
            {metricValue}
          </span>
          <span style={{ fontFamily: FONT_SERIF, fontSize: Math.round(height * 0.036), fontWeight: 600, color: accent }}>
            {metricUnit}
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 18, marginTop: 14, width: Math.min(540, width * 0.42) }}>
          <span style={{ fontFamily: FONT_MONO, fontSize: 13, letterSpacing: 2, color: "#94a3b8" }}>{originCode}</span>
          <div style={{ flex: 1, height: 1, background: "rgba(148,163,184,0.28)", position: "relative" }}>
            <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${prog * 100}%`, background: accent }} />
            <div style={{ position: "absolute", left: `${prog * 100}%`, top: -3, width: 7, height: 7, borderRadius: "50%", background: "#fef3c7", boxShadow: `0 0 12px ${accent}` }} />
          </div>
          <span style={{ fontFamily: FONT_MONO, fontSize: 13, letterSpacing: 2, color: "#94a3b8" }}>{destCode}</span>
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: Math.round(height * 0.28),
          left: 0,
          right: 0,
          textAlign: "center",
          opacity: interpolate(prog, [0.15, 0.45], [0, 0.78], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
          pointerEvents: "none",
        }}
      >
        <div style={{ fontFamily: FONT_SERIF, fontSize: 18, fontStyle: "italic", letterSpacing: 6, color: "#cbd5e1" }}>
          {regionEn}
        </div>
        <div style={{ fontFamily: FONT_SERIF, fontSize: 15, letterSpacing: 8, color: "rgba(148,163,184,0.75)", marginTop: 6 }}>
          {regionZh}
        </div>
      </div>
    </AbsoluteFill>
  );
};
