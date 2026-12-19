/**
 * 1,800 颗 AdditiveBlending 三维粒子系统（ParticleVortex3D）。
 * 支持旋涡汇聚（vortex）、矢量流场（flow_field）与几何体形态变换（morph_torus）。
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export type ParticleMode = "vortex" | "flow_field" | "morph_torus";

export interface ParticleVortex3DProps {
  count?: number;
  mode?: ParticleMode;
  accentColor?: string;
  secondaryColor?: string;
}

export const ParticleVortex3D: React.FC<ParticleVortex3DProps> = ({
  count = 1800,
  mode = "vortex",
  accentColor = "#38BDF8",
  secondaryColor = "#818CF8",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / Math.max(1, fps);

  const morphProgress = spring({
    frame: Math.max(0, frame - 3),
    fps,
    config: { damping: 16, stiffness: 68, mass: 1.1 },
  });

  // 确定性粒子种子（黄金角分布 + 伪随机半径）
  const seeds = useMemo(() => {
    const arr = new Float32Array(count * 4);
    for (let i = 0; i < count; i++) {
      const s1 = Math.sin(i * 12.9898 + 78.233) * 43758.5453;
      const r1 = s1 - Math.floor(s1);
      const s2 = Math.sin(i * 39.3468 + 11.135) * 24634.6345;
      const r2 = s2 - Math.floor(s2);
      const s3 = Math.sin(i * 73.156 + 52.235) * 19534.2341;
      const r3 = s3 - Math.floor(s3);
      arr[i * 4 + 0] = r1; // u
      arr[i * 4 + 1] = r2; // v
      arr[i * 4 + 2] = r3; // w
      arr[i * 4 + 3] = (i / count) * Math.PI * 2; // golden base
    }
    return arr;
  }, [count]);

  const { geometry } = useMemo(() => {
    const geo = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const c1 = new THREE.Color(accentColor);
    const c2 = new THREE.Color(secondaryColor);
    const cWhite = new THREE.Color("#FFFFFF");

    for (let i = 0; i < count; i++) {
      const mixRatio = seeds[i * 4 + 2];
      const col = c1.clone().lerp(c2, mixRatio);
      if (i % 9 === 0) col.lerp(cWhite, 0.65);
      // 乘以 1.8 提升至 HDR 触发 Bloom
      colors[i * 3 + 0] = col.r * 1.8;
      colors[i * 3 + 1] = col.g * 1.8;
      colors[i * 3 + 2] = col.b * 1.8;
    }

    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    return { geometry: geo };
  }, [count, accentColor, secondaryColor, seeds]);

  // 逐帧确定性更新粒子 3D 位置（完全基于 frame/t，零状态累加）
  const posAttr = geometry.getAttribute("position") as THREE.BufferAttribute;
  const arr = posAttr.array as Float32Array;

  for (let i = 0; i < count; i++) {
    const u = seeds[i * 4 + 0];
    const v = seeds[i * 4 + 1];
    const w = seeds[i * 4 + 2];
    const theta0 = u * Math.PI * 2;
    const phi0 = Math.acos(2 * v - 1);

    // 初始四散星云
    const scatterR = 3.2 + w * 4.8;
    const sx = scatterR * Math.sin(phi0) * Math.cos(theta0);
    const sy = scatterR * Math.cos(phi0) * 0.85;
    const sz = scatterR * Math.sin(phi0) * Math.sin(theta0);

    let tx = sx;
    let ty = sy;
    let tz = sz;

    if (mode === "vortex") {
      const swirlAngle = theta0 + t * (1.2 + (1 - w) * 1.8) + w * 4.5;
      const radius = 0.45 + w * 3.1;
      tx = Math.cos(swirlAngle) * radius;
      ty = (v - 0.5) * 3.8 * (0.4 + w * 0.6) + Math.sin(swirlAngle * 2.0) * 0.28;
      tz = Math.sin(swirlAngle) * radius;
    } else if (mode === "morph_torus") {
      // 收束为高速旋转的 3D 环形能量核（Torus）
      const majorR = 2.05;
      const minorR = 0.52 + (w - 0.5) * 0.25;
      const a = theta0 + t * 0.85;
      const b = v * Math.PI * 2 + t * 1.6;
      tx = (majorR + minorR * Math.cos(b)) * Math.cos(a);
      ty = minorR * Math.sin(b) * 1.25;
      tz = (majorR + minorR * Math.cos(b)) * Math.sin(a);
    } else {
      // 矢量流场高速推进
      const zFlow = ((w * 14.0 + t * 4.2) % 14.0) - 7.0;
      const rFlow = 1.4 + u * 3.4;
      const ang = theta0 + zFlow * 0.25 + t * 0.6;
      tx = Math.cos(ang) * rFlow;
      ty = Math.sin(ang) * rFlow * 0.85;
      tz = zFlow;
    }

    arr[i * 3 + 0] = interpolate(morphProgress, [0, 1], [sx, tx]);
    arr[i * 3 + 1] = interpolate(morphProgress, [0, 1], [sy, ty]);
    arr[i * 3 + 2] = interpolate(morphProgress, [0, 1], [sz, tz]);
  }
  posAttr.needsUpdate = true;

  return (
    <points geometry={geometry}>
      <pointsMaterial
        size={0.075}
        vertexColors
        transparent
        opacity={0.92}
        blending={THREE.AdditiveBlending}
        depthWrite={false}
        toneMapped={false}
      />
    </points>
  );
};
