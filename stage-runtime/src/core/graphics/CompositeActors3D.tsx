/**
 * CompositeActors3D（WP4 3D 造型升维复合构件库）：
 * 1. DelayRenderGuard：让 Suspense 异步加载的 .glb/.gltf 模型与 window.__clipforge.loadScene() 完美同步；
 * 2. GltfHeroActor：封装 GLTFModelActor 高精 PBR 模型加载；
 * 3. TechPedestalActor：带物理倒角金属基座 + 自发光霓虹灯带环的复合工业展台；
 * 4. RoundedBevelBox：替代僵硬原始 Box，自带高光物理倒角与细分曲率。
 */

import React, { Suspense, useEffect } from "react";
import { RoundedBox } from "@react-three/drei";
import { continueRender, delayRender } from "../../../bridge/remotion-shim";
import { GLTFModelActor } from "./GLTFModelActor";
import { PbrMaterial, type PbrMaterialPreset } from "./PbrMaterials";

const DelayRenderGuard: React.FC<{ label: string }> = ({ label }) => {
  useEffect(() => {
    const h = delayRender(label);
    return () => {
      continueRender(h);
    };
  }, [label]);
  return null;
};

export const GltfHeroActor: React.FC<{
  src: string;
  targetSize?: number;
  materialOverride?: PbrMaterialPreset;
  overrideColor?: string;
}> = ({ src, targetSize = 2.6, materialOverride, overrideColor }) => (
  <Suspense fallback={<DelayRenderGuard label={`gltf:${src}`} />}>
    <GLTFModelActor
      src={src}
      targetSize={targetSize}
      materialOverride={materialOverride}
      overrideColor={overrideColor}
    />
  </Suspense>
);

export const TechPedestalActor: React.FC<{ accentColor?: string }> = ({ accentColor = "#38bdf8" }) => (
  <group>
    {/* 底层倒角拉丝钛金属基座 */}
    <RoundedBox args={[3.4, 0.36, 3.4]} radius={0.09} smoothness={5} position={[0, 0.18, 0]} castShadow receiveShadow>
      <PbrMaterial preset="obsidian_ceramic" color="#1e293b" />
    </RoundedBox>
    {/* 顶部自发光全息导光环（精确触发克制 Bloom 辉光） */}
    <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0.38, 0]}>
      <torusGeometry args={[1.38, 0.032, 16, 64]} />
      <meshStandardMaterial color={accentColor} emissive={accentColor} emissiveIntensity={2.2} toneMapped={false} />
    </mesh>
    {/* 四个角落精雕金属铆钉立柱 */}
    {[
      [-1.35, 0.42, -1.35],
      [1.35, 0.42, -1.35],
      [-1.35, 0.42, 1.35],
      [1.35, 0.42, 1.35],
    ].map(([x, y, z], i) => (
      <mesh key={i} position={[x, y, z]} castShadow>
        <cylinderGeometry args={[0.07, 0.09, 0.24, 16]} />
        <PbrMaterial preset="brushed_titanium" color="#94a3b8" />
      </mesh>
    ))}
  </group>
);

export const RoundedBevelBox: React.FC<{
  size?: [number, number, number];
  radius?: number;
  children?: React.ReactNode;
}> = ({ size = [1.15, 1.15, 1.15], radius = 0.14, children }) => (
  <RoundedBox args={size} radius={radius} smoothness={6} castShadow receiveShadow>
    {children}
  </RoundedBox>
);
