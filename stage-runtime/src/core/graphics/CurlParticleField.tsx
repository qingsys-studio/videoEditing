/**
 * CurlParticleField: 基于开源 cabbibo/glsl-curl-noise (MIT) 的 GPU 流体涡流粒子物理场
 * 支持 4 种物理场模式并联动音乐节拍脉冲 beatPulse。
 */
import React, { useMemo } from "react";
import * as THREE from "three";
import { useCurrentFrame, useVideoConfig } from "remotion";

export type CurlFieldMode = "vortex" | "flow_ribbon" | "magnetic_assemble" | "beat_burst";

export interface CurlParticleFieldProps {
  count?: number;
  mode?: CurlFieldMode;
  primaryColor?: string;
  secondaryColor?: string;
  radius?: number;
  speed?: number;
  beatPulse?: number;
  pointSize?: number;
}

const VERTEX_SHADER = /* glsl */ `
uniform float uTime;
uniform float uMode;
uniform float uBeat;
uniform float uPointSize;
attribute vec3 aSeed;
varying float vMix;
varying float vAlpha;

// Ashima 3D Simplex Noise + cabbibo/glsl-curl-noise (MIT)
vec4 permute(vec4 x){return mod(((x*34.0)+1.0)*x, 289.0);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159 - 0.85373472095314 * r;}

float snoise(vec3 v){
  const vec2 C = vec2(1.0/6.0, 1.0/3.0);
  const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
  vec3 i  = floor(v + dot(v, C.yyy));
  vec3 x0 = v - i + dot(i, C.xxx);
  vec3 g = step(x0.yzx, x0.xyz);
  vec3 l = 1.0 - g;
  vec3 i1 = min(g.xyz, l.zxy);
  vec3 i2 = max(g.xyz, l.zxy);
  vec3 x1 = x0 - i1 + C.xxx;
  vec3 x2 = x0 - i2 + C.yyy;
  vec3 x3 = x0 - D.yyy;
  i = mod(i, 289.0);
  vec4 p = permute(permute(permute(
             i.z + vec4(0.0, i1.z, i2.z, 1.0))
           + i.y + vec4(0.0, i1.y, i2.y, 1.0))
           + i.x + vec4(0.0, i1.x, i2.x, 1.0));
  float n_ = 1.0/7.0;
  vec3 ns = n_ * D.wyz - D.xzx;
  vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
  vec4 x_ = floor(j * ns.z);
  vec4 y_ = floor(j - 7.0 * x_);
  vec4 x = x_ * ns.x + ns.yyyy;
  vec4 y = y_ * ns.x + ns.yyyy;
  vec4 h = 1.0 - abs(x) - abs(y);
  vec4 b0 = vec4(x.xy, y.xy);
  vec4 b1 = vec4(x.zw, y.zw);
  vec4 s0 = floor(b0)*2.0 + 1.0;
  vec4 s1 = floor(b1)*2.0 + 1.0;
  vec4 sh = -step(h, vec4(0.0));
  vec4 a0 = b0.xzyw + s0.xzyw*sh.xxyy;
  vec4 a1 = b1.xzyw + s1.xzyw*sh.zzww;
  vec3 p0 = vec3(a0.xy, h.x);
  vec3 p1 = vec3(a0.zw, h.y);
  vec3 p2 = vec3(a1.xy, h.z);
  vec3 p3 = vec3(a1.zw, h.w);
  vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
  p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
  vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
  m = m * m;
  return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
}

vec3 snoiseVec3(vec3 x){
  return vec3(
    snoise(x),
    snoise(vec3(x.y - 19.1, x.z + 33.4, x.x + 47.2)),
    snoise(vec3(x.z + 74.2, x.x - 124.5, x.y + 99.4))
  );
}

vec3 curlNoise(vec3 p){
  const float e = 0.1;
  vec3 dx = vec3(e, 0.0, 0.0);
  vec3 dy = vec3(0.0, e, 0.0);
  vec3 dz = vec3(0.0, 0.0, e);
  vec3 px0 = snoiseVec3(p - dx); vec3 px1 = snoiseVec3(p + dx);
  vec3 py0 = snoiseVec3(p - dy); vec3 py1 = snoiseVec3(p + dy);
  vec3 pz0 = snoiseVec3(p - dz); vec3 pz1 = snoiseVec3(p + dz);
  float x = py1.z - py0.z - pz1.y + pz0.y;
  float y = pz1.x - pz0.x - px1.z + px0.z;
  float z = px1.y - px0.y - py1.x + py0.x;
  return normalize(vec3(x, y, z) / (2.0 * e) + vec3(0.0001));
}

void main() {
  vec3 pos = position;
  vec3 curl = curlNoise(pos * 0.32 + vec3(0.0, uTime * 0.25, uTime * 0.18));

  if (uMode < 0.5) {
    // vortex
    float ang = uTime * (0.35 + aSeed.x * 0.45);
    float c = cos(ang); float s = sin(ang);
    pos.xz = mat2(c, -s, s, c) * pos.xz;
    pos += curl * (0.65 + uBeat * 0.35);
  } else if (uMode < 1.5) {
    // flow_ribbon
    pos.x += sin(uTime * 0.7 + pos.y * 0.8) * 0.6;
    pos += curl * (1.15 + uBeat * 0.4);
  } else if (uMode < 2.5) {
    // magnetic_assemble: 随时间向中心精密核心磁吸汇聚
    float pull = smoothstep(0.0, 1.0, clamp(uTime * 0.35, 0.0, 1.0));
    pos = mix(pos * 1.9 + curl * 1.4, pos * 0.42 + curl * 0.18, pull);
  } else {
    // beat_burst
    pos += normalize(pos + vec3(0.001)) * (uBeat * 0.85) + curl * 0.75;
  }

  vMix = clamp(aSeed.y * 0.65 + length(curl) * 0.25, 0.0, 1.0);
  vAlpha = 0.55 + 0.45 * sin(uTime * 2.0 + aSeed.z * 6.2831);

  vec4 mvPosition = modelViewMatrix * vec4(pos, 1.0);
  gl_Position = projectionMatrix * mvPosition;
  gl_PointSize = (uPointSize * (0.65 + aSeed.x * 0.9) * (1.0 + uBeat * 0.35)) * (12.0 / max(1.5, -mvPosition.z));
}
`;

const FRAGMENT_SHADER = /* glsl */ `
uniform vec3 uColorA;
uniform vec3 uColorB;
varying float vMix;
varying float vAlpha;

void main() {
  float d = length(gl_PointCoord - vec2(0.5));
  if (d > 0.5) discard;
  float glow = pow(1.0 - d * 2.0, 2.2);
  vec3 col = mix(uColorA, uColorB, vMix);
  gl_FragColor = vec4(col * 1.45, glow * vAlpha * 0.88);
}
`;

const MODE_INDEX: Record<CurlFieldMode, number> = {
  vortex: 0,
  flow_ribbon: 1,
  magnetic_assemble: 2,
  beat_burst: 3,
};

export const CurlParticleField: React.FC<CurlParticleFieldProps> = ({
  count = 2400,
  mode = "vortex",
  primaryColor = "#38bdf8",
  secondaryColor = "#c084fc",
  radius = 4.2,
  speed = 1.0,
  beatPulse = 0,
  pointSize = 4.2,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = (frame / Math.max(1, fps)) * speed;

  const { geometry, uniforms } = useMemo(() => {
    const positions = new Float32Array(count * 3);
    const seeds = new Float32Array(count * 3);
    let s = 1337;
    const rand = () => {
      s = (s * 16807) % 2147483647;
      return (s - 1) / 2147483646;
    };
    for (let i = 0; i < count; i++) {
      const u = rand();
      const v = rand();
      const theta = u * Math.PI * 2;
      const phi = Math.acos(2 * v - 1);
      const r = radius * (0.35 + Math.pow(rand(), 0.6) * 0.65);
      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.cos(phi) * 0.72;
      positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
      seeds[i * 3] = rand();
      seeds[i * 3 + 1] = rand();
      seeds[i * 3 + 2] = rand();
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("aSeed", new THREE.BufferAttribute(seeds, 3));
    const uni = {
      uTime: { value: 0 },
      uMode: { value: MODE_INDEX[mode] ?? 0 },
      uBeat: { value: 0 },
      uPointSize: { value: pointSize },
      uColorA: { value: new THREE.Color(primaryColor) },
      uColorB: { value: new THREE.Color(secondaryColor) },
    };
    return { geometry: geo, uniforms: uni };
  }, [count, radius, mode, primaryColor, secondaryColor, pointSize]);

  uniforms.uTime.value = t;
  uniforms.uBeat.value = beatPulse;

  return (
    <points geometry={geometry} frustumCulled={false}>
      <shaderMaterial
        vertexShader={VERTEX_SHADER}
        fragmentShader={FRAGMENT_SHADER}
        uniforms={uniforms}
        transparent
        depthWrite={false}
        blending={THREE.AdditiveBlending}
      />
    </points>
  );
};
