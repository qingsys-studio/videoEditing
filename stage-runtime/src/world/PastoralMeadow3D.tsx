/**
 * PastoralMeadow3D（童话牧羊 3D 故事舞台）：
 * 注入顶层唯一控制反转宿主 LookDevHost，全部角色与相机动画由命令式 registerFrameTick 同步驱动。
 */

import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { AbsoluteFill, interpolate, registerFrameTick, useVideoConfig } from "../../bridge/remotion-shim";
import { LookDevHost } from "../core/graphics/LookDevHost";
import { CurlParticleField } from "../core/graphics/CurlParticleField";

export type MeadowMood = "morning" | "forest_lost" | "sunset_home";

export interface PastoralMeadow3DProps {
  mood: MeadowMood;
  cutStartSec: number;
  cutEndSec: number;
}

/** 软萌棉花糖小羊（多团雪白羊毛球 + 小黑脸 + 垂耳朵 + 四条小短腿） */
const FluffySheep: React.FC<{
  sheepRef: (el: THREE.Group | null) => void;
  position: [number, number, number];
  rotationY?: number;
  scale?: number;
  bellGold?: boolean;
}> = ({ sheepRef, position, rotationY = 0, scale = 1, bellGold = false }) => (
  <group ref={sheepRef} position={position} rotation={[0, rotationY, 0]} scale={[scale, scale, scale]}>
    {/* 软绵绵羊毛身体集群 */}
    <mesh position={[0, 0.56, 0]} castShadow receiveShadow>
      <sphereGeometry args={[0.38, 24, 24]} />
      <meshPhysicalMaterial color="#fffaf0" roughness={0.78} metalness={0.02} clearcoat={0.12} />
    </mesh>
    <mesh position={[-0.18, 0.62, 0.14]} castShadow>
      <sphereGeometry args={[0.26, 20, 20]} />
      <meshPhysicalMaterial color="#ffffff" roughness={0.8} />
    </mesh>
    <mesh position={[0.18, 0.6, -0.1]} castShadow>
      <sphereGeometry args={[0.27, 20, 20]} />
      <meshPhysicalMaterial color="#fffdf7" roughness={0.8} />
    </mesh>
    <mesh position={[0, 0.72, -0.14]} castShadow>
      <sphereGeometry args={[0.24, 20, 20]} />
      <meshPhysicalMaterial color="#ffffff" roughness={0.82} />
    </mesh>
    {/* 小尾巴 */}
    <mesh position={[0, 0.52, -0.4]} castShadow>
      <sphereGeometry args={[0.12, 16, 16]} />
      <meshPhysicalMaterial color="#ffffff" roughness={0.82} />
    </mesh>
    {/* 小黑脸与蓬松额头毛 */}
    <mesh position={[0, 0.64, 0.42]} castShadow>
      <sphereGeometry args={[0.2, 20, 20]} />
      <meshPhysicalMaterial color="#3b2f2f" roughness={0.62} />
    </mesh>
    <mesh position={[0, 0.8, 0.36]} castShadow>
      <sphereGeometry args={[0.14, 16, 16]} />
      <meshPhysicalMaterial color="#ffffff" roughness={0.8} />
    </mesh>
    {/* 垂下来的两只小耳朵 */}
    <mesh position={[-0.2, 0.66, 0.38]} rotation={[0, 0, 0.55]} castShadow>
      <capsuleGeometry args={[0.045, 0.11, 8, 12]} />
      <meshPhysicalMaterial color="#2d2424" roughness={0.65} />
    </mesh>
    <mesh position={[0.2, 0.66, 0.38]} rotation={[0, 0, -0.55]} castShadow>
      <capsuleGeometry args={[0.045, 0.11, 8, 12]} />
      <meshPhysicalMaterial color="#2d2424" roughness={0.65} />
    </mesh>
    {/* 亮晶晶小眼睛 */}
    <mesh position={[-0.08, 0.69, 0.59]}>
      <sphereGeometry args={[0.028, 12, 12]} />
      <meshStandardMaterial color="#ffffff" emissive="#ffffff" emissiveIntensity={0.8} />
    </mesh>
    <mesh position={[0.08, 0.69, 0.59]}>
      <sphereGeometry args={[0.028, 12, 12]} />
      <meshStandardMaterial color="#ffffff" emissive="#ffffff" emissiveIntensity={0.8} />
    </mesh>
    {/* 金色小铜铃 */}
    {bellGold && (
      <mesh position={[0, 0.42, 0.34]}>
        <sphereGeometry args={[0.065, 16, 16]} />
        <meshStandardMaterial color="#fbbf24" emissive="#f59e0b" emissiveIntensity={1.6} metalness={0.9} roughness={0.2} />
      </mesh>
    )}
    {/* 四条小短腿 */}
    {[
      [-0.14, 0.18, 0.18],
      [0.14, 0.18, 0.18],
      [-0.14, 0.18, -0.18],
      [0.14, 0.18, -0.18],
    ].map(([lx, ly, lz], i) => (
      <mesh key={i} position={[lx, ly, lz]} castShadow>
        <cylinderGeometry args={[0.045, 0.04, 0.34, 12]} />
        <meshPhysicalMaterial color="#3b2f2f" roughness={0.7} />
      </mesh>
    ))}
  </group>
);

/** 扎着红蝴蝶结、穿红斗篷与奶油白裙、手握牧羊杖的小女孩阿朵 */
const ShepherdGirl: React.FC<{
  girlRef: React.RefObject<THREE.Group | null>;
  staffRef: React.RefObject<THREE.Group | null>;
  position: [number, number, number];
  rotationY?: number;
  withLantern?: boolean;
}> = ({ girlRef, staffRef, position, rotationY = 0, withLantern = false }) => (
  <group ref={girlRef} position={position} rotation={[0, rotationY, 0]}>
    {/* 奶油白蓬蓬裙 */}
    <mesh position={[0, 0.62, 0]} castShadow receiveShadow>
      <coneGeometry args={[0.42, 0.88, 28]} />
      <meshPhysicalMaterial color="#fffbeb" roughness={0.55} clearcoat={0.18} />
    </mesh>
    {/* 温暖小红斗篷 */}
    <mesh position={[0, 0.96, 0]} castShadow>
      <coneGeometry args={[0.36, 0.48, 28]} />
      <meshPhysicalMaterial color="#ef4444" roughness={0.48} clearcoat={0.25} />
    </mesh>
    {/* 两条小腿与小靴子 */}
    <mesh position={[-0.12, 0.14, 0]} castShadow>
      <cylinderGeometry args={[0.06, 0.07, 0.28, 14]} />
      <meshPhysicalMaterial color="#78350f" roughness={0.55} />
    </mesh>
    <mesh position={[0.12, 0.14, 0]} castShadow>
      <cylinderGeometry args={[0.06, 0.07, 0.28, 14]} />
      <meshPhysicalMaterial color="#78350f" roughness={0.55} />
    </mesh>
    {/* 圆润可爱的小脑袋 */}
    <mesh position={[0, 1.38, 0]} castShadow>
      <sphereGeometry args={[0.27, 28, 28]} />
      <meshPhysicalMaterial color="#fde6d2" roughness={0.45} clearcoat={0.15} />
    </mesh>
    {/* 暖棕色蓬松短发 */}
    <mesh position={[0, 1.44, -0.05]} castShadow>
      <sphereGeometry args={[0.285, 24, 24]} />
      <meshPhysicalMaterial color="#5c3a21" roughness={0.62} />
    </mesh>
    {/* 头顶亮红色大蝴蝶结 */}
    <mesh position={[-0.12, 1.71, 0.04]} rotation={[0, 0, 0.35]} castShadow>
      <sphereGeometry args={[0.095, 16, 16]} />
      <meshPhysicalMaterial color="#f43f5e" roughness={0.35} clearcoat={0.5} />
    </mesh>
    <mesh position={[0.12, 1.71, 0.04]} rotation={[0, 0, -0.35]} castShadow>
      <sphereGeometry args={[0.095, 16, 16]} />
      <meshPhysicalMaterial color="#f43f5e" roughness={0.35} clearcoat={0.5} />
    </mesh>
    {/* 眼睛与粉红腮红 */}
    <mesh position={[-0.09, 1.38, 0.24]}>
      <sphereGeometry args={[0.032, 12, 12]} />
      <meshStandardMaterial color="#1e1b4b" />
    </mesh>
    <mesh position={[0.09, 1.38, 0.24]}>
      <sphereGeometry args={[0.032, 12, 12]} />
      <meshStandardMaterial color="#1e1b4b" />
    </mesh>
    <mesh position={[-0.15, 1.31, 0.22]}>
      <sphereGeometry args={[0.038, 12, 12]} />
      <meshStandardMaterial color="#fda4af" />
    </mesh>
    <mesh position={[0.15, 1.31, 0.22]}>
      <sphereGeometry args={[0.038, 12, 12]} />
      <meshStandardMaterial color="#fda4af" />
    </mesh>
    {/* 右手牧羊杖（或温暖发光小灯笼） */}
    <group ref={staffRef} position={[0.38, 0.9, 0.14]}>
      <mesh position={[0, 0.05, 0]} castShadow>
        <cylinderGeometry args={[0.025, 0.03, 1.75, 12]} />
        <meshPhysicalMaterial color="#92400e" roughness={0.65} />
      </mesh>
      <mesh position={[0.08, 0.92, 0]} rotation={[0, 0, Math.PI * 0.5]} castShadow>
        <torusGeometry args={[0.11, 0.025, 12, 24, Math.PI * 1.25]} />
        <meshPhysicalMaterial color="#b45309" roughness={0.6} />
      </mesh>
      {withLantern && (
        <mesh position={[0.18, 0.72, 0]}>
          <sphereGeometry args={[0.12, 16, 16]} />
          <meshStandardMaterial color="#fef08a" emissive="#fbbf24" emissiveIntensity={2.8} toneMapped={false} />
        </mesh>
      )}
    </group>
  </group>
);

/** 童话三层松树 */
const PineTree: React.FC<{ position: [number, number, number]; scale?: number; tint?: string }> = ({
  position,
  scale = 1,
  tint = "#15803d",
}) => (
  <group position={position} scale={[scale, scale, scale]}>
    <mesh position={[0, 0.55, 0]} castShadow>
      <cylinderGeometry args={[0.14, 0.2, 1.1, 14]} />
      <meshPhysicalMaterial color="#713f12" roughness={0.8} />
    </mesh>
    <mesh position={[0, 1.4, 0]} castShadow receiveShadow>
      <coneGeometry args={[0.92, 1.25, 20]} />
      <meshPhysicalMaterial color={tint} roughness={0.72} />
    </mesh>
    <mesh position={[0, 2.05, 0]} castShadow receiveShadow>
      <coneGeometry args={[0.72, 1.1, 20]} />
      <meshPhysicalMaterial color="#16a34a" roughness={0.7} />
    </mesh>
    <mesh position={[0, 2.6, 0]} castShadow>
      <coneGeometry args={[0.48, 0.85, 20]} />
      <meshPhysicalMaterial color="#22c55e" roughness={0.68} />
    </mesh>
  </group>
);

const MeadowImperativeController: React.FC<{
  mood: MeadowMood;
  cutStartSec: number;
  cutEndSec: number;
  girlRef: React.RefObject<THREE.Group | null>;
  staffRef: React.RefObject<THREE.Group | null>;
  sheepRefs: React.MutableRefObject<Array<THREE.Group | null>>;
  sheepBasePos: Array<[number, number, number]>;
  dandelionRef: React.RefObject<THREE.Mesh | null>;
}> = ({ mood, cutStartSec, cutEndSec, girlRef, staffRef, sheepRefs, sheepBasePos, dandelionRef }) => {
  const { camera, scene } = useThree();

  useEffect(() => {
    const tick = (timeSec: number) => {
      const span = Math.max(0.2, cutEndSec - cutStartSec);
      const p = Math.min(1, Math.max(0, (timeSec - cutStartSec) / span));
      const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;

      if (mood === "morning") {
        const angle = interpolate(eased, [0, 1], [-0.42, 0.38]);
        const radius = interpolate(eased, [0, 1], [8.2, 6.2]);
        camera.position.set(Math.sin(angle) * radius, interpolate(eased, [0, 1], [3.6, 2.5]), Math.cos(angle) * radius);
        camera.lookAt(0, 0.95, 0);
      } else if (mood === "forest_lost") {
        const x = interpolate(eased, [0, 1], [-2.8, 1.8]);
        camera.position.set(x, 2.35, 6.4);
        camera.lookAt(interpolate(eased, [0, 1], [-0.4, 0.9]), 1.0, 0.2);
      } else {
        // sunset_home：落日余晖缓缓拉远升起
        const angle = interpolate(eased, [0, 1], [0.35, -0.25]);
        const radius = interpolate(eased, [0, 1], [5.8, 8.8]);
        camera.position.set(Math.sin(angle) * radius, interpolate(eased, [0, 1], [2.2, 3.8]), Math.cos(angle) * radius);
        camera.lookAt(0, 1.15, -0.5);
      }
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld(true);

      if (girlRef.current) {
        const breathe = Math.sin(timeSec * 2.4) * 0.04;
        if (mood === "forest_lost") {
          girlRef.current.position.x = interpolate(eased, [0, 1], [-3.2, -0.5]);
          girlRef.current.position.y = Math.abs(Math.sin(timeSec * 4.5)) * 0.08;
        } else {
          girlRef.current.position.y = breathe;
        }
      }
      if (staffRef.current) {
        staffRef.current.rotation.z = Math.sin(timeSec * (mood === "sunset_home" ? 4.2 : 2.0)) * 0.22;
      }

      for (let i = 0; i < sheepBasePos.length; i++) {
        const s = sheepRefs.current[i];
        if (!s) continue;
        const [bx, by, bz] = sheepBasePos[i];
        const hop = Math.max(0, Math.sin(timeSec * 3.6 + i * 1.35)) * (mood === "sunset_home" ? 0.26 : 0.14);
        s.position.set(bx, by + hop, bz);
        s.rotation.x = Math.sin(timeSec * 2.2 + i) * 0.08;
      }

      if (dandelionRef.current) {
        dandelionRef.current.position.set(
          1.4 + Math.sin(timeSec * 1.8) * 0.55,
          1.85 + Math.cos(timeSec * 2.1) * 0.35,
          0.5 + Math.sin(timeSec * 1.4) * 0.35
        );
      }

      scene.updateMatrixWorld(true);
    };

    tick(cutStartSec);
    return registerFrameTick(tick);
  }, [camera, scene, mood, cutStartSec, cutEndSec, girlRef, staffRef, sheepRefs, sheepBasePos, dandelionRef]);

  return null;
};

export const PastoralMeadow3D: React.FC<PastoralMeadow3DProps> = ({ mood, cutStartSec, cutEndSec }) => {
  const { width, height } = useVideoConfig();
  const girlRef = useRef<THREE.Group | null>(null);
  const staffRef = useRef<THREE.Group | null>(null);
  const sheepRefs = useRef<Array<THREE.Group | null>>([]);
  const dandelionRef = useRef<THREE.Mesh | null>(null);

  const isSunset = mood === "sunset_home";
  const isForest = mood === "forest_lost";
  const skyBg = isSunset ? "#3b1d36" : isForest ? "#13293d" : "#1e3a5f";
  const hillColor = isSunset ? "#3f6212" : isForest ? "#14532d" : "#228b22";

  const sheepPositions: Array<[number, number, number]> = isForest
    ? [[1.25, 0.0, 0.45]]
    : [
        [-2.1, 0.0, 0.9],
        [-1.2, 0.0, 1.5],
        [1.4, 0.0, 1.2],
        [2.3, 0.0, 0.5],
        [0.4, 0.0, 2.0],
      ];

  return (
    <AbsoluteFill style={{ background: skyBg, overflow: "hidden" }}>
      <LookDevHost pipeline="toon_anime" background={skyBg} width={width} height={height}>
        <MeadowImperativeController
          mood={mood}
          cutStartSec={cutStartSec}
          cutEndSec={cutEndSec}
          girlRef={girlRef}
          staffRef={staffRef}
          sheepRefs={sheepRefs}
          sheepBasePos={sheepPositions}
          dandelionRef={dandelionRef}
        />

        {/* 起伏的童话绿草山丘 */}
        <mesh position={[0, -5.85, 0]} receiveShadow>
          <sphereGeometry args={[6.2, 48, 32]} />
          <meshPhysicalMaterial color={hillColor} roughness={0.86} metalness={0.02} />
        </mesh>
        <mesh position={[-5.5, -5.4, -4.5]} receiveShadow>
          <sphereGeometry args={[5.8, 36, 24]} />
          <meshPhysicalMaterial color={isSunset ? "#4d7c0f" : "#15803d"} roughness={0.88} />
        </mesh>
        <mesh position={[5.8, -5.5, -5.0]} receiveShadow>
          <sphereGeometry args={[6.0, 36, 24]} />
          <meshPhysicalMaterial color={isSunset ? "#365314" : "#166534"} roughness={0.88} />
        </mesh>

        {/* 落日蜂蜜大太阳 / 清晨暖日 */}
        <mesh position={[0, isSunset ? 3.2 : 5.6, -12]}>
          <sphereGeometry args={[isSunset ? 2.4 : 1.3, 32, 32]} />
          <meshStandardMaterial
            color={isSunset ? "#fb923c" : "#fef08a"}
            emissive={isSunset ? "#f97316" : "#fde047"}
            emissiveIntensity={2.4}
            toneMapped={false}
          />
        </mesh>

        {/* 远景童话松树群 */}
        <PineTree position={[-4.2, -0.1, -3.2]} scale={1.15} />
        <PineTree position={[-2.6, -0.05, -4.0]} scale={0.9} />
        <PineTree position={[3.6, -0.1, -3.4]} scale={1.25} />
        <PineTree position={[4.8, -0.15, -2.1]} scale={0.95} />
        {isForest && (
          <>
            <PineTree position={[0.2, -0.05, -2.5]} scale={1.35} tint="#14532d" />
            <PineTree position={[2.4, -0.05, -1.6]} scale={1.1} tint="#166534" />
            {/* 吸引小卷毛的发光金色蒲公英 */}
            <mesh ref={dandelionRef} position={[1.4, 1.85, 0.5]}>
              <sphereGeometry args={[0.16, 20, 20]} />
              <meshStandardMaterial color="#fef08a" emissive="#fbbf24" emissiveIntensity={3.2} toneMapped={false} />
            </mesh>
          </>
        )}

        {/* 主角：小牧羊女阿朵 */}
        <ShepherdGirl
          girlRef={girlRef}
          staffRef={staffRef}
          position={isForest ? [-2.2, 0, 0.3] : [0, 0, -0.2]}
          rotationY={isForest ? 0.85 : 0}
          withLantern={isForest}
        />

        {/* 棉花糖小羊群 */}
        {sheepPositions.map((pos, idx) => (
          <FluffySheep
            key={idx}
            sheepRef={(el) => {
              sheepRefs.current[idx] = el;
            }}
            position={pos}
            rotationY={isForest ? -0.6 : idx % 2 === 0 ? 0.5 : -0.45}
            scale={idx === 0 ? 1.05 : 0.92}
            bellGold={idx === 0}
          />
        ))}

        {/* 漫天漂浮的暖金蒲公英与萤火虫粒子 */}
        <CurlParticleField
          count={240}
          mode="flow_ribbon"
          primaryColor={isSunset ? "#fb923c" : "#fef08a"}
          secondaryColor={isSunset ? "#f472b6" : "#86efac"}
          radius={8.5}
          speed={0.35}
          pointSize={24}
        />
      </LookDevHost>
    </AbsoluteFill>
  );
};
