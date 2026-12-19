/**
 * ProceduralVoxelBuilder3D（voxel_scene_builder_3d · 工业级棚拍渲染版）：
 * 强制运行在 IndustrialStudioRig3D 统一工业渲染底座之上（HDRI 环境光罩 + 2048 柔和阴影 + ContactShadows 接触阴影 + ACES 电影调色）。
 * 三段式动画：全息线框蓝图预显 -> 体素积木带过冲弹簧飞入落位 -> 温润清漆粘土/拉丝金属 PBR 实体化 + 棚拍柔光倒影。
 */

import React, { Suspense, useMemo } from "react";
import * as THREE from "three";
import { useTexture } from "@react-three/drei";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";
import { IndustrialStudioRig3D } from "../../core/graphics/IndustrialStudioRig3D.js";
import { resolveVoxelBlueprint, type VoxelBlock } from "./voxelBlueprints.js";

const BoothPosterOverlay: React.FC<{ imgUrl: string; reveal: number }> = ({ imgUrl, reveal }) => {
  const tex = useTexture(imgUrl);
  tex.colorSpace = THREE.SRGBColorSpace;
  if (reveal <= 0.02) return null;
  return (
    <mesh position={[0, 0.23, -0.84]} scale={[reveal, reveal, 1]} receiveShadow>
      <planeGeometry args={[3.35, 1.88]} />
      <meshBasicMaterial map={tex} color="#dce2ea" toneMapped={true} transparent opacity={reveal} />
    </mesh>
  );
};

const VoxelActorMesh: React.FC<{
  block: VoxelBlock;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ block, frame, fps, durationInFrames }) => {
  const startFrame = Math.round(block.delay * durationInFrames * 0.56);
  // 使用临界阻尼 + overshootClamping 杜绝数百块积木落位后的高频来回震荡抖动
  const s = spring({
    frame: Math.max(0, frame - startFrame),
    fps,
    config: { damping: 24, stiffness: 135, mass: 0.85, overshootClamping: true },
  });
  const sx = block.sx ?? 0.2;
  const sy = block.sy ?? 0.2;
  const sz = block.sz ?? 0.2;

  const px = block.x + block.fromOffset[0] * (1 - s);
  const py = block.y + block.fromOffset[1] * (1 - s);
  const pz = block.z + block.fromOffset[2] * (1 - s);
  const rotY = (1 - s) * 0.85;
  const curScale = interpolate(s, [0, 0.2, 1], [0.001, 0.9, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // 入场前半段保留青色全息线框蓝图，落位后平滑褪去实体化
  const wireOpacity = interpolate(s, [0, 0.62, 0.92], [0.52, 0.3, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const isGlossyDesk = block.layer === "structure" && (block.roughness ?? 0.45) <= 0.36;

  return (
    <group>
      {wireOpacity > 0.03 && (
        <mesh position={[block.x, block.y, block.z]}>
          <boxGeometry args={[sx, sy, sz]} />
          <meshBasicMaterial color="#38bdf8" wireframe transparent opacity={wireOpacity} />
        </mesh>
      )}
      {s > 0.01 && (
        <mesh
          position={[px, py, pz]}
          rotation={[0, rotY, 0]}
          scale={[curScale, curScale, curScale]}
          castShadow
          receiveShadow
        >
          <boxGeometry args={[sx, sy, sz]} />
          <meshPhysicalMaterial
            color={block.color}
            roughness={isGlossyDesk ? 0.16 : (block.roughness ?? 0.44)}
            metalness={isGlossyDesk ? 0.38 : (block.metalness ?? 0.08)}
            clearcoat={isGlossyDesk ? 0.72 : 0.24}
            clearcoatRoughness={isGlossyDesk ? 0.18 : 0.38}
            emissive={block.emissive || "#000000"}
            emissiveIntensity={block.emissiveIntensity ?? 0}
          />
        </mesh>
      )}
    </group>
  );
};

export const ProceduralVoxelBuilder3D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;
  const imgs = extractScreenshotUrls(spec);
  const accent = String(p.accent_color || "#e5a952");
  const preset = String(p.blueprint_preset || (imgs.length > 0 ? "expo_booth_assembly" : "voxel_cat_desk"));
  const blocks = useMemo(() => resolveVoxelBlueprint(preset, accent), [preset, accent]);

  const prog = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const camAngle = interpolate(prog, [0, 1], [-0.42, 0.2]);
  const camDist = interpolate(prog, [0, 0.72, 1], [5.8, 4.75, 4.35]);
  const camY = interpolate(prog, [0, 1], [1.45, 0.72]);

  const posterReveal = spring({
    frame: Math.max(0, frame - Math.round(durationInFrames * 0.54)),
    fps,
    config: { damping: 16, stiffness: 100 },
  });

  const isExpo = preset.includes("expo") || preset.includes("booth");
  const isCat = preset.includes("cat");

  return (
    <AbsoluteFill style={{ fontFamily: FONT_SANS }}>
      <IndustrialStudioRig3D
        width={width}
        height={height}
        cameraPosition={[Math.sin(camAngle) * camDist, camY, Math.cos(camAngle) * camDist]}
        cameraFov={38}
        bgColor={isCat ? "#16152b" : "#0e1322"}
        backdropGradient={
          isCat
            ? "radial-gradient(ellipse 72% 62% at 52% 40%, #2b2754 0%, #171630 56%, #0b0b18 100%)"
            : "radial-gradient(ellipse 75% 65% at 50% 42%, #1e2944 0%, #101628 58%, #070a14 100%)"
        }
        envPreset="hdri_studio_small"
        envIntensity={0.46}
        envRotationY={prog * 0.5}
        accentColor={accent}
        showContactShadows={true}
        contactShadowY={isCat ? -0.36 : -1.08}
        contactShadowScale={isCat ? 6.5 : 11}
        bloomThreshold={0.96}
        bloomIntensity={0.18}
      >
        {/* 哑光深色棚拍地台（接收真实主光软阴影，绝不镜面反白） */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.26, 0]} receiveShadow>
          <planeGeometry args={[28, 28]} />
          <meshStandardMaterial color={isCat ? "#0d0c18" : "#0a0e1a"} roughness={0.92} metalness={0.04} />
        </mesh>

        {/* 前半段微弱透视蓝图网格（实体化后优雅退隐，不抢实体质感） */}
        <gridHelper
          args={[18, 28, "#284c7a", "#17253e"]}
          position={[0, -1.25, 0]}
        />

        {/* 橘猫工位专属：显示器射向键盘与猫爪的柔和微光 */}
        {isCat && <pointLight position={[-1.2, 0.25, 0.65]} intensity={0.42} color="#cbd5ff" distance={4.5} decay={2} />}

        <group position={[0, 0.15, 0]}>
          {blocks.map((blk, idx) => (
            <VoxelActorMesh key={idx} block={blk} frame={frame} fps={fps} durationInFrames={durationInFrames} />
          ))}
          {isExpo && imgs[0] && (
            <Suspense fallback={null}>
              <BoothPosterOverlay imgUrl={imgs[0]} reveal={posterReveal} />
            </Suspense>
          )}
        </group>
      </IndustrialStudioRig3D>

      {/* 极克制微距进度角标 */}
      <div
        style={{
          position: "absolute",
          right: 36,
          top: 28,
          fontFamily: FONT_MONO,
          fontSize: 12,
          letterSpacing: 2.2,
          color: "rgba(203, 213, 225, 0.62)",
          pointerEvents: "none",
        }}
      >
        VOXEL ASSEMBLY · {Math.round(prog * 100)}%
      </div>
    </AbsoluteFill>
  );
};
