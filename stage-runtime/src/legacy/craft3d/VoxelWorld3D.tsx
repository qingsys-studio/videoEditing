/**
 * 方向 C：真 Three.js 3D 光照积木物理世界（VoxelWorld3D）
 * - 真正运行在 <ThreeCanvas> 的 PBR 立体彩色积木方块 + 真实三点光照与高光反射；
 * - 26 块高饱和立体方块带重力弹簧砸落、悬浮自转，环绕着中央 3D 悬浮产品巨幕；
 * - 摄影机平滑弧线环绕，兼顾 Vibemotion 潮玩创意感与电影级 3D 空间光影！
 */

import React, { useEffect, useMemo, useState } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, continueRender, delayRender, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";

const CUBE_COLORS = ["#FDE047", "#FB7185", "#34D399", "#38BDF8", "#C084FC", "#FB923C"];

function useSharpTexture(url: string | undefined): THREE.Texture | null {
  const [tex, setTex] = useState<THREE.Texture | null>(null);
  useEffect(() => {
    if (!url) return;
    const handle = delayRender(`voxel-3d-tex-${url.slice(-24)}`);
    const loader = new THREE.TextureLoader();
    loader.setCrossOrigin("anonymous");
    loader.load(
      url,
      (loaded) => {
        loaded.colorSpace = THREE.SRGBColorSpace;
        loaded.anisotropy = 16;
        loaded.needsUpdate = true;
        setTex(loaded);
        continueRender(handle);
      },
      undefined,
      () => continueRender(handle)
    );
  }, [url]);
  return tex;
}

const OrbitCamera: React.FC<{ progress: number }> = ({ progress }) => {
  const { camera } = useThree();
  const angle = interpolate(progress, [0, 1], [-0.42, 0.28]);
  const radius = interpolate(progress, [0, 0.5, 1], [7.2, 5.4, 4.9]);
  const camY = interpolate(progress, [0, 1], [1.6, 0.5]);
  camera.position.set(Math.sin(angle) * radius, camY, Math.cos(angle) * radius);
  camera.lookAt(0, 0.2, 0);
  return null;
};

const CenterScreen: React.FC<{ url?: string; beatPulse: number }> = ({ url, beatPulse }) => {
  const tex = useSharpTexture(url);
  const s = 1 + beatPulse * 0.025;
  return (
    <group position={[0, 0.35, 0]} scale={[s, s, 1]}>
      <mesh position={[0, 0, -0.1]}>
        <boxGeometry args={[4.4, 2.55, 0.16]} />
        <meshStandardMaterial color="#0F172A" metalness={0.65} roughness={0.25} />
      </mesh>
      <mesh position={[0, 0, -0.02]}>
        <boxGeometry args={[4.28, 2.44, 0.04]} />
        <meshBasicMaterial color="#FDE047" />
      </mesh>
      <mesh position={[0, 0, 0.02]}>
        <planeGeometry args={[4.16, 2.34]} />
        {tex ? <meshBasicMaterial map={tex} toneMapped={false} /> : <meshBasicMaterial color="#1E293B" />}
      </mesh>
    </group>
  );
};

export const VoxelWorld3D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "真 3D 积木宇宙 · 物理光影");
  const subline = String(props.subline || "THREE.JS VOXEL WORLD // REAL LIGHTING");
  const urls = extractScreenshotUrls(spec);
  const beatPulse = computeBeatPulse(frame, fps, spec);
  const prog = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  const t = frame / Math.max(1, fps);

  const cubes = useMemo(
    () =>
      Array.from({ length: 26 }).map((_, i) => {
        const ring = i < 14 ? 4.05 : 5.2;
        const a = (i / (i < 14 ? 14 : 12)) * Math.PI * 2;
        return {
          x: Math.cos(a) * ring,
          y: ((i % 5) - 2) * 0.78 + 0.3,
          z: Math.sin(a) * ring * 0.45 - 1.35,
          size: 0.32 + (i % 4) * 0.12,
          color: CUBE_COLORS[i % CUBE_COLORS.length],
          delay: (i % 10) * 2,
          speed: 0.8 + (i % 4) * 0.35,
        };
      }),
    []
  );

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B192C", overflow: "hidden", fontFamily: FONT_SANS }}>
      <ThreeCanvas width={width} height={height} camera={{ fov: 46, near: 0.1, far: 80 }} gl={{ antialias: true, preserveDrawingBuffer: true }}>
        <color attach="background" args={["#0D1F36"]} />
        <ambientLight intensity={0.75} />
        <directionalLight position={[6, 9, 7]} intensity={2.1} color="#FFFBEB" />
        <pointLight position={[-5, 3, 4]} intensity={2.6} color="#FB7185" />
        <pointLight position={[5, -1, 4]} intensity={2.4} color="#34D399" />

        <OrbitCamera progress={prog} />

        {/* 底部柔和反光舞台台面 */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.65, 0]}>
          <circleGeometry args={[12, 48]} />
          <meshStandardMaterial color="#132944" metalness={0.5} roughness={0.35} />
        </mesh>

        {/* 26 块真 3D 物理材质彩色积木块（重力弹落 + 实时光照自转） */}
        {cubes.map((c, idx) => {
          const drop = spring({ frame: Math.max(0, frame - c.delay), fps, config: { damping: 11, stiffness: 120 } });
          const yPos = interpolate(drop, [0, 1], [c.y + 4.5, c.y]) + Math.sin(t * 2.2 + idx) * 0.14;
          const sc = drop * (1 + beatPulse * 0.08);
          return (
            <mesh
              key={idx}
              position={[c.x, yPos, c.z]}
              rotation={[t * c.speed + idx, t * c.speed * 0.8 + idx, 0]}
              scale={[sc, sc, sc]}
            >
              <boxGeometry args={[c.size, c.size, c.size]} />
              <meshStandardMaterial color={c.color} metalness={0.22} roughness={0.22} />
            </mesh>
          );
        })}

        {/* 中央悬浮 3D 产品巨幕 */}
        <CenterScreen url={urls[0]} beatPulse={beatPulse} />
      </ThreeCanvas>

      {/* 顶部标题 */}
      <div style={{ position: "absolute", top: height * 0.045, left: width * 0.055, zIndex: 10, pointerEvents: "none" }}>
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#FDE047", letterSpacing: 2.5, fontWeight: 800 }}>{subline}</div>
        <div style={{ fontSize: Math.round(height * 0.042), fontWeight: 900, color: "#FFF", textShadow: "0 4px 20px rgba(0,0,0,0.75)" }}>{headline}</div>
      </div>
    </AbsoluteFill>
  );
};
