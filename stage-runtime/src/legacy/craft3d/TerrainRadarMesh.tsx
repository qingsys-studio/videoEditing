/**
 * 3D 线框地形 / 空间测绘网格（TerrainRadarMesh）。
 * 基于确定性高度噪点与自定义 GLSL Shader，渲染 HDR 发光等高线、经纬测绘网格与雷达扫描波。
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { useCurrentFrame, useVideoConfig } from "remotion";

export interface TerrainRadarMeshProps {
  accentColor?: string;
  secondaryColor?: string;
  elevationScale?: number;
  position?: [number, number, number];
}

const VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uElevation;
  varying float vHeight;
  varying vec2 vUv;
  varying vec3 vWorldPos;

  float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }

  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash(i);
    float b = hash(i + vec2(1.0, 0.0));
    float c = hash(i + vec2(0.0, 1.0));
    float d = hash(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
  }

  float fbm(vec2 p) {
    float v = 0.0;
    float amp = 0.52;
    for (int i = 0; i < 4; i++) {
      v += amp * noise(p);
      p *= 2.06;
      amp *= 0.48;
    }
    return v;
  }

  void main() {
    vUv = uv;
    vec3 pos = position;
    vec2 sampleCoord = pos.xz * 0.24 + vec2(0.0, -uTime * 0.42);
    float h = fbm(sampleCoord) * uElevation;
    // 中心盆地微凹 + 两侧山脊抬升，增强空间纵深
    float ridge = smoothstep(1.5, 9.5, abs(pos.x)) * 1.15;
    pos.y += h * (0.65 + ridge) - 0.8;
    vHeight = pos.y;
    vec4 wp = modelMatrix * vec4(pos, 1.0);
    vWorldPos = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform vec3 uAccent;
  uniform vec3 uSecondary;
  varying float vHeight;
  varying vec2 vUv;
  varying vec3 vWorldPos;

  void main() {
    // 发光等高线
    float contour = abs(fract(vHeight * 2.2) - 0.5);
    float contourLine = 1.0 - smoothstep(0.0, 0.08, contour);

    // 经纬测绘线
    vec2 grid = abs(fract(vUv * 28.0 - 0.5) - 0.5);
    float gridLine = 1.0 - smoothstep(0.0, 0.055, min(grid.x, grid.y));

    // 环形雷达扫描波（周期性由中心向外扩散）
    float dist = length(vWorldPos.xz);
    float radarRadius = mod(uTime * 4.8, 14.0);
    float radarWave = exp(-pow((dist - radarRadius) * 1.6, 2.0));

    // 边缘距离柔化
    float edgeFade = 1.0 - smoothstep(7.5, 13.5, dist);

    vec3 baseCol = mix(uSecondary * 0.35, uAccent * 1.2, clamp((vHeight + 1.0) * 0.45, 0.0, 1.0));
    vec3 col = baseCol * (0.18 + gridLine * 0.72 + contourLine * 1.15);
    // HDR 泛光高能雷达波（> 1.0 触发真实 Bloom）
    col += uAccent * radarWave * 2.6;

    float alpha = clamp((0.28 + gridLine * 0.45 + contourLine * 0.65 + radarWave * 0.85) * edgeFade, 0.0, 1.0);
    gl_FragColor = vec4(col, alpha);
  }
`;

export const TerrainRadarMesh: React.FC<TerrainRadarMeshProps> = ({
  accentColor = "#38BDF8",
  secondaryColor = "#818CF8",
  elevationScale = 2.4,
  position = [0, -2.2, 0],
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / Math.max(1, fps);

  const geometry = useMemo(() => {
    const geo = new THREE.PlaneGeometry(26, 26, 92, 92);
    geo.rotateX(-Math.PI / 2);
    return geo;
  }, []);

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      vertexShader: VERTEX_SHADER,
      fragmentShader: FRAGMENT_SHADER,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      wireframe: false,
      side: THREE.DoubleSide,
      uniforms: {
        uTime: { value: 0 },
        uElevation: { value: elevationScale },
        uAccent: { value: new THREE.Color(accentColor) },
        uSecondary: { value: new THREE.Color(secondaryColor) },
      },
    });
  }, [accentColor, secondaryColor, elevationScale]);

  material.uniforms.uTime.value = t;
  material.uniforms.uElevation.value = elevationScale;

  return (
    <group position={position}>
      {/* 主着色器等高线与雷达地形 */}
      <mesh geometry={geometry} material={material} />
      {/* 极细线框增强测绘几何感 */}
      <mesh geometry={geometry} position={[0, 0.02, 0]}>
        <meshBasicMaterial
          color={accentColor}
          wireframe
          transparent
          opacity={0.14}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </mesh>
    </group>
  );
};
