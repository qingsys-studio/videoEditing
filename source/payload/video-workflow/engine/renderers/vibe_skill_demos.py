"""Vibe-Motion 编译级效果 Demo 技能参考库（Few-Shot Compiled Skill Demos）。

解决大模型盲写 R3F / Three.js 代码容易触发 TypeScript 类型错误或堆砌简陋方块的问题：
提供经过 `tsc --noEmit` 100% 实测通过的高质感 `@studio3d` 代码范式，供 AI 导演按镜头隐喻自由借鉴改写。
"""

from __future__ import annotations

VIBE_COMPILED_SKILL_DEMOS = """
【已验证 100% 编译通过的 Vibe-Motion 3D 技能参考范式（请学习其 import 与组件结构，结合本镜隐喻自由发挥）】

/// 技能范式 A：2D 平面折叠跃迁为 3D 立体玻璃/金属展架（适合：2D->3D 联动、空间展开、结构蜕变）
```tsx
import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { CinemaCameraRig, CurlParticleField, PbrMaterial, StudioEnvironment } from "@studio3d";

export default function ShotScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const fold = spring({ frame, fps, config: { damping: 15, stiffness: 75 } });
  const wingAngle = interpolate(fold, [0, 1], [0, 0.62]);
  const t = frame / Math.max(1, fps);

  return (
    <>
      <color attach="background" args={["#050914"]} />
      <StudioEnvironment preset="neon_cyber_rim" intensity={1.35} rotationY={t * 0.2} />
      <ambientLight intensity={0.3} />
      <directionalLight position={[5, 8, 5]} intensity={2.0} />
      <CinemaCameraRig preset="low_angle_hero" distance={5.0} />

      <group rotation={[0.08, Math.sin(t * 0.5) * 0.22, 0]} position={[0, 0.1, 0]}>
        {/* 中央主折射晶体展板 */}
        <mesh position={[0, 0, 0]}>
          <boxGeometry args={[1.6, 1.9, 0.12]} />
          <PbrMaterial preset="liquid_crystal" color="#bae6fd" />
        </mesh>
        {/* 左侧从 2D 平面折叠立起的侧翼 */}
        <group position={[-0.82, 0, 0]} rotation={[0, wingAngle, 0]}>
          <mesh position={[-0.62, 0, 0]}>
            <boxGeometry args={[1.2, 1.75, 0.09]} />
            <PbrMaterial preset="iridescent_holo" color="#38bdf8" />
          </mesh>
        </group>
        {/* 右侧同步折叠立起的侧翼 */}
        <group position={[0.82, 0, 0]} rotation={[0, -wingAngle, 0]}>
          <mesh position={[0.62, 0, 0]}>
            <boxGeometry args={[1.2, 1.75, 0.09]} />
            <PbrMaterial preset="iridescent_holo" color="#f59e0b" />
          </mesh>
        </group>
        {/* 底部拉丝钛金属承托环 */}
        <mesh position={[0, -1.15, 0]} rotation={[Math.PI / 2, 0, t * 0.4]}>
          <torusGeometry args={[1.9, 0.04, 24, 96]} />
          <PbrMaterial preset="brushed_titanium" />
        </mesh>
      </group>

      <CurlParticleField count={1800} mode="magnetic_assemble" primaryColor="#38bdf8" secondaryColor="#f59e0b" radius={4.4} />
    </>
  );
}
```
""".strip()
