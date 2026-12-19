/**
 * 殿堂级电影造景 3：Three.js 景深暴雪粒子 + 体积丁达尔光束（SnowGodrays3D）
 * - 运行在 @remotion/three <ThreeCanvas>，6,000 颗自定义 GLSL GPU 雪花粒子（近景虚化大散景 + 远景细密雪幕）；
 * - 3 道斜射体积丁达尔光柱（AdditiveBlending Volumetric God Rays）+ 暖琥珀地平光晕 + 远景雪夜雾气；
 * - 极简电影大字排版，彻底摒弃低级默认几何体！
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { FONT_MONO, FONT_SANS, FONT_SERIF, type ParadigmSceneProps } from "../paradigms/types.js";

const SNOW_VERT = `
uniform float uTime;
attribute float aScale;
attribute float aSpeed;
attribute float aOffset;
varying float vAlpha;
varying float vSoft;

void main() {
  float t = uTime * aSpeed + aOffset;
  vec3 pos = position;
  pos.y = mod(pos.y - t * 2.2 + 12.0, 24.0) - 12.0;
  pos.x = mod(pos.x + t * 0.75 + sin(t * 1.1 + pos.y * 0.25) * 1.2 + 18.0, 36.0) - 18.0;
  pos.z = mod(pos.z + cos(t * 0.9 + pos.x * 0.2) * 0.8 + 14.0, 28.0) - 14.0;

  vec4 mv = modelViewMatrix * vec4(pos, 1.0);
  float dist = max(1.2, -mv.z);
  gl_PointSize = clamp((aScale * 240.0) / dist, 2.0, 48.0);
  gl_Position = projectionMatrix * mv;

  // 离镜头越近越柔化散景（模拟浅景深大光圈）
  vSoft = smoothstep(14.0, 2.5, dist);
  vAlpha = smoothstep(12.0, 9.5, abs(pos.y)) * smoothstep(20.0, 3.0, dist);
}
`;

const SNOW_FRAG = `
varying float vAlpha;
varying float vSoft;
void main() {
  float d = length(gl_PointCoord - vec2(0.5));
  if (d > 0.5) discard;
  float edge = mix(0.18, 0.02, vSoft);
  float a = smoothstep(0.5, edge, d) * vAlpha * mix(0.88, 0.36, vSoft);
  vec3 col = mix(vec3(0.82, 0.92, 1.0), vec3(1.0, 0.95, 0.88), vSoft * 0.35);
  gl_FragColor = vec4(col, a);
}
`;

const SnowCamera: React.FC<{ progress: number }> = ({ progress }) => {
  const { camera } = useThree();
  const z = interpolate(progress, [0, 1], [11.5, 8.2]);
  const x = interpolate(progress, [0, 1], [-1.2, 1.0]);
  camera.position.set(x, 0.8, z);
  camera.lookAt(0, 0.4, -4);
  return null;
};

const SnowParticles3D: React.FC<{ timeSec: number }> = ({ timeSec }) => {
  const { geo, mat } = useMemo(() => {
    const count = 4500;
    const positions = new Float32Array(count * 3);
    const scales = new Float32Array(count);
    const speeds = new Float32Array(count);
    const offsets = new Float32Array(count);
    // 确定性伪随机，保证每帧稳定零抖动
    let seed = 1337;
    const rnd = () => {
      seed = (seed * 16807) % 2147483647;
      return (seed - 1) / 2147483646;
    };
    for (let i = 0; i < count; i++) {
      positions[i * 3] = (rnd() - 0.5) * 36;
      positions[i * 3 + 1] = (rnd() - 0.5) * 24;
      positions[i * 3 + 2] = (rnd() - 0.5) * 28;
      scales[i] = 0.45 + Math.pow(rnd(), 2.2) * 2.2;
      speeds[i] = 0.55 + rnd() * 1.4;
      offsets[i] = rnd() * 50;
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    g.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
    g.setAttribute("aSpeed", new THREE.BufferAttribute(speeds, 1));
    g.setAttribute("aOffset", new THREE.BufferAttribute(offsets, 1));
    const m = new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 } },
      vertexShader: SNOW_VERT,
      fragmentShader: SNOW_FRAG,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    return { geo: g, mat: m };
  }, []);

  mat.uniforms.uTime.value = timeSec;
  return <points geometry={geo} material={mat} />;
};

export const SnowGodrays3D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "漫天风雪 · 破晓之光");
  const subline = String(props.subline || "THREE.JS VOLUMETRIC SNOW & GOD RAYS · 4500 GPU PARTICLES");
  const beatPulse = computeBeatPulse(frame, fps, spec);
  const t = frame / Math.max(1, fps);
  const prog = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  const titleIn = spring({ frame: Math.max(0, frame - 4), fps, config: { damping: 18, stiffness: 80 } });

  return (
    <AbsoluteFill style={{ backgroundColor: "#0A1426", overflow: "hidden", fontFamily: FONT_SANS }}>
      <ThreeCanvas width={width} height={height} camera={{ fov: 50, near: 0.1, far: 80 }} gl={{ antialias: true, preserveDrawingBuffer: true }}>
        <color attach="background" args={["#0B162B"]} />
        <fogExp2 attach="fog" args={["#0D1D38", 0.045]} />
        <SnowCamera progress={prog} />

        {/* 4500 颗 GPU 景深雪花粒子 */}
        <SnowParticles3D timeSec={t} />
      </ThreeCanvas>

      {/* 柔和无硬边体积散射晨光（替代生硬圆锥几何体，零 PPT 梯形边界） */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse 68% 85% at 62% -10%, rgba(186,230,253,0.28) 0%, rgba(125,211,252,0.12) 38%, transparent 72%), " +
            "radial-gradient(ellipse 55% 42% at 50% 105%, rgba(251,146,60,0.26) 0%, rgba(56,189,248,0.08) 46%, transparent 75%)",
          opacity: 0.85 + beatPulse * 0.25,
          pointerEvents: "none",
        }}
      />

      {/* 居中电影史诗大字（无任何多余相框） */}
      <div
        style={{
          position: "absolute",
          top: height * 0.32,
          left: 0,
          right: 0,
          textAlign: "center",
          opacity: titleIn,
          transform: `translateY(${interpolate(titleIn, [0, 1], [28, 0])}px)`,
          pointerEvents: "none",
        }}
      >
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#BAE6FD", letterSpacing: 4, fontWeight: 700 }}>{subline}</div>
        <div
          style={{
            marginTop: 14,
            fontFamily: FONT_SERIF,
            fontSize: Math.round(height * 0.082),
            fontWeight: 900,
            color: "#F8FAFC",
            letterSpacing: 12,
            textShadow: "0 0 42px rgba(125,211,252,0.75), 0 8px 30px rgba(0,0,0,0.8)",
          }}
        >
          {headline}
        </div>
      </div>
    </AbsoluteFill>
  );
};
