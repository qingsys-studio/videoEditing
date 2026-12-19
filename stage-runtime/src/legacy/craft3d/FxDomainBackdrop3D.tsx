/**
 * 多领域场景特效背景几何体组件（FxDomainBackdrop3D）。
 * 为 6 大领域 FX Style Library 提供可辨识的三维背景几何原语：
 * - cad_blueprint_grid     : 精密工业 CAD 正交蓝图网格 + 旋转校准环
 * - warm_organic_ribbons   : 温暖生活有机流体弧环 + 柔光浮球
 * - playful_blocks         : 儿童教育高饱和几何积木块阵（Q弹浮动）
 * - anime_speed_lines      : 二次元放射状高能速度线与十字星芒
 * - voxel_arcade_grid      : 游戏体素街机方块矩阵与霓虹脉冲柱
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { useCurrentFrame, useVideoConfig } from "remotion";

export interface FxDomainBackdrop3DProps {
  geometryKind: string;
  accentColor: string;
  secondaryColor: string;
}

export const FxDomainBackdrop3D: React.FC<FxDomainBackdrop3DProps> = ({
  geometryKind,
  accentColor,
  secondaryColor,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / Math.max(1, fps);
  const kind = geometryKind.toLowerCase();

  const items = useMemo(() => {
    const arr: Array<{ pos: [number, number, number]; scale: number; phase: number; colorIdx: number }> = [];
    for (let i = 0; i < 36; i++) {
      const a = (i / 36) * Math.PI * 2;
      const r = 3.2 + (i % 5) * 1.15;
      arr.push({
        pos: [Math.cos(a) * r, ((i % 7) - 3) * 0.85, Math.sin(a) * r - 2.6],
        scale: 0.22 + (i % 4) * 0.12,
        phase: i * 0.45,
        colorIdx: i % 2,
      });
    }
    return arr;
  }, []);

  if (kind === "cad_blueprint_grid") {
    return (
      <group position={[0, -2.2, -2.0]}>
        <gridHelper args={[24, 32, accentColor, secondaryColor]} />
        <mesh rotation={[Math.PI / 2, 0, t * 0.25]} position={[0, 1.4, -1.5]}>
          <torusGeometry args={[3.6, 0.02, 12, 72]} />
          <meshBasicMaterial color={accentColor} transparent opacity={0.65} />
        </mesh>
        <mesh rotation={[Math.PI / 2, 0, -t * 0.18]} position={[0, 1.4, -1.5]}>
          <torusGeometry args={[4.8, 0.015, 12, 72]} />
          <meshBasicMaterial color={secondaryColor} transparent opacity={0.45} />
        </mesh>
      </group>
    );
  }

  if (kind === "warm_organic_ribbons") {
    return (
      <group position={[0, 0.2, -3.2]}>
        {[0, 1, 2].map((i) => (
          <mesh
            key={`ribbon-${i}`}
            rotation={[0.4 + i * 0.35 + t * 0.12, t * 0.16 * (i % 2 === 0 ? 1 : -1), i * 0.6]}
            position={[0, (i - 1) * 0.7, -i * 0.6]}
          >
            <torusKnotGeometry args={[2.2 + i * 0.5, 0.04, 96, 12, 2, 3]} />
            <meshStandardMaterial
              color={i % 2 === 0 ? accentColor : secondaryColor}
              roughness={0.4}
              metalness={0.15}
              transparent
              opacity={0.42}
            />
          </mesh>
        ))}
      </group>
    );
  }

  if (kind === "playful_blocks") {
    return (
      <group>
        {items.slice(0, 24).map((it, idx) => (
          <mesh
            key={`block-${idx}`}
            position={[
              it.pos[0],
              it.pos[1] + Math.sin(t * 2.6 + it.phase) * 0.35,
              it.pos[2],
            ]}
            rotation={[t * 0.8 + it.phase, t * 0.6, 0]}
          >
            {idx % 3 === 0 ? (
              <boxGeometry args={[it.scale * 1.4, it.scale * 1.4, it.scale * 1.4]} />
            ) : idx % 3 === 1 ? (
              <octahedronGeometry args={[it.scale * 1.1]} />
            ) : (
              <sphereGeometry args={[it.scale * 0.9, 16, 16]} />
            )}
            <meshStandardMaterial
              color={it.colorIdx === 0 ? accentColor : secondaryColor}
              roughness={0.35}
              metalness={0.05}
            />
          </mesh>
        ))}
      </group>
    );
  }

  if (kind === "anime_speed_lines") {
    return (
      <group position={[0, 0.2, -3.5]} rotation={[0, 0, t * 0.35]}>
        {items.map((it, idx) => {
          const angle = (idx / items.length) * Math.PI * 2;
          const pulse = 1 + Math.sin(t * 10 + idx) * 0.35;
          return (
            <mesh
              key={`speed-${idx}`}
              position={[Math.cos(angle) * 4.2, Math.sin(angle) * 4.2, -1]}
              rotation={[0, 0, angle]}
            >
              <boxGeometry args={[3.4 * pulse, 0.035, 0.035]} />
              <meshBasicMaterial
                color={idx % 2 === 0 ? accentColor : secondaryColor}
                transparent
                opacity={0.78}
                blending={THREE.AdditiveBlending}
              />
            </mesh>
          );
        })}
      </group>
    );
  }

  if (kind === "voxel_arcade_grid") {
    return (
      <group position={[0, -2.5, -2.6]}>
        <gridHelper args={[20, 20, accentColor, secondaryColor]} />
        {items.slice(0, 28).map((it, idx) => {
          const h = 0.4 + Math.abs(Math.sin(t * 2.2 + it.phase)) * 1.6;
          return (
            <mesh key={`voxel-${idx}`} position={[it.pos[0], h * 0.5, it.pos[2]]}>
              <boxGeometry args={[0.38, h, 0.38]} />
              <meshStandardMaterial
                color={it.colorIdx === 0 ? accentColor : secondaryColor}
                emissive={it.colorIdx === 0 ? accentColor : secondaryColor}
                emissiveIntensity={0.65}
              />
            </mesh>
          );
        })}
      </group>
    );
  }

  return null;
};
