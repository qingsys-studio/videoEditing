/**
 * 方向 A：真 Three.js 3D 镜面空间走廊 & 悬浮电影巨幕（CinemaCorridor3D）
 * - 运行在 @remotion/three <ThreeCanvas> 真 3D 光照引擎，禁用全屏 Bloom/色差以死保截图文字 100% 锐利；
 * - 16x 各向异性清晰纹理 + 悬浮金属边框巨幕阵列 + 真 3D 镜面地面倒影 + 发光空间拱门走廊；
 * - 电影级摄影机从远景大仰角沿走廊高速俯冲穿梭，最终平滑推正定格于主巨幕特写！
 */

import React, { useEffect, useMemo, useState } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, continueRender, delayRender, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";

function useSharpTexture(url: string | undefined): THREE.Texture | null {
  const [tex, setTex] = useState<THREE.Texture | null>(null);
  useEffect(() => {
    if (!url) return;
    const handle = delayRender(`load-3d-tex-${url.slice(-24)}`);
    const loader = new THREE.TextureLoader();
    loader.setCrossOrigin("anonymous");
    loader.load(
      url,
      (loaded) => {
        loaded.colorSpace = THREE.SRGBColorSpace;
        loaded.anisotropy = 16;
        loaded.minFilter = THREE.LinearMipmapLinearFilter;
        loaded.magFilter = THREE.LinearFilter;
        loaded.needsUpdate = true;
        setTex(loaded);
        continueRender(handle);
      },
      undefined,
      () => {
        continueRender(handle);
      }
    );
  }, [url]);
  return tex;
}

const CorridorCameraRig: React.FC<{ progress: number; beatPulse: number }> = ({ progress, beatPulse }) => {
  const { camera } = useThree();
  // 电影级推镜：从 Z=10.5 偏斜高位俯冲穿过走廊，最终精准停在 Z=4.1 正视主巨幕
  const camZ = interpolate(progress, [0, 0.72, 1], [10.6, 4.35, 3.85]);
  const camX = interpolate(progress, [0, 0.72, 1], [-2.4, 0.18, 0.0]);
  const camY = interpolate(progress, [0, 0.72, 1], [1.9, 0.35, 0.25]) + beatPulse * 0.04;
  camera.position.set(camX, camY, camZ);
  camera.lookAt(0, 0.22, 0);
  return null;
};

const ScreenPanel3D: React.FC<{
  url?: string;
  position: [number, number, number];
  rotation?: [number, number, number];
  size?: [number, number];
  accent?: string;
  withReflection?: boolean;
}> = ({ url, position, rotation = [0, 0, 0], size = [4.2, 2.36], accent = "#38BDF8", withReflection = true }) => {
  const tex = useSharpTexture(url);
  const [w, h] = size;
  return (
    <group position={position} rotation={rotation}>
      {/* 金属倒角厚边框背板 */}
      <mesh position={[0, 0, -0.06]}>
        <boxGeometry args={[w + 0.18, h + 0.18, 0.09]} />
        <meshStandardMaterial color="#1E293B" metalness={0.85} roughness={0.22} />
      </mesh>
      {/* 霓虹发光边缘细框 */}
      <mesh position={[0, 0, -0.02]}>
        <boxGeometry args={[w + 0.08, h + 0.08, 0.03]} />
        <meshBasicMaterial color={accent} />
      </mesh>
      {/* 100% 清晰无泛光的产品主屏 */}
      <mesh position={[0, 0, 0.01]}>
        <planeGeometry args={[w, h]} />
        {tex ? <meshBasicMaterial map={tex} toneMapped={false} /> : <meshBasicMaterial color="#0F172A" />}
      </mesh>
      {/* 真实 3D 地面镜像倒影 */}
      {withReflection && tex ? (
        <mesh position={[0, -h - 0.32, 0.01]} scale={[1, -0.65, 1]}>
          <planeGeometry args={[w, h]} />
          <meshBasicMaterial map={tex} transparent opacity={0.22} toneMapped={false} />
        </mesh>
      ) : null}
    </group>
  );
};

export const CinemaCorridor3D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "真 3D 电影空间 · 巨幕穿梭");
  const subline = String(props.subline || "THREE.JS CINEMA CORRIDOR // 16X SHARP");
  const urls = extractScreenshotUrls(spec);

  const beatPulse = computeBeatPulse(frame, fps, spec);
  const prog = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  const titleIn = spring({ frame: Math.max(0, frame - 8), fps, config: { damping: 16, stiffness: 90 } });

  const archZ = useMemo(() => [-4, -1.5, 1.0, 3.5, 6.0, 8.5], []);
  const stars = useMemo(
    () =>
      Array.from({ length: 60 }).map((_, i) => ({
        x: ((i * 37) % 16) - 8,
        y: ((i * 23) % 7) - 1.2,
        z: ((i * 19) % 16) - 6,
      })),
    []
  );

  return (
    <AbsoluteFill style={{ backgroundColor: "#060B18", overflow: "hidden", fontFamily: FONT_SANS }}>
      <ThreeCanvas width={width} height={height} camera={{ fov: 44, near: 0.1, far: 100 }} gl={{ antialias: true, preserveDrawingBuffer: true }}>
        <color attach="background" args={["#070D1D"]} />
        <fog attach="fog" args={["#070D1D", 6, 22]} />
        <ambientLight intensity={0.75} />
        <directionalLight position={[5, 8, 6]} intensity={1.8} color="#7DD3FC" />
        <pointLight position={[-4, 3, 4]} intensity={2.4 + beatPulse * 1.5} color="#C084FC" />
        <pointLight position={[4, 2, 3]} intensity={2.2 + beatPulse * 1.4} color="#38BDF8" />

        <CorridorCameraRig progress={prog} beatPulse={beatPulse} />

        {/* 深邃镜面网格地板 */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.35, 2]}>
          <planeGeometry args={[36, 36]} />
          <meshStandardMaterial color="#0B1328" metalness={0.82} roughness={0.18} />
        </mesh>
        <gridHelper args={[32, 32, "#38BDF8", "#1E293B"]} position={[0, -1.34, 2]} />

        {/* 空间走廊发光拱门阵列 */}
        {archZ.map((z, idx) => (
          <group key={idx} position={[0, 0.8, z]}>
            <mesh position={[-4.8, 0, 0]}>
              <boxGeometry args={[0.1, 4.4, 0.1]} />
              <meshBasicMaterial color={idx % 2 === 0 ? "#38BDF8" : "#A855F7"} />
            </mesh>
            <mesh position={[4.8, 0, 0]}>
              <boxGeometry args={[0.1, 4.4, 0.1]} />
              <meshBasicMaterial color={idx % 2 === 0 ? "#38BDF8" : "#A855F7"} />
            </mesh>
            <mesh position={[0, 2.2, 0]}>
              <boxGeometry args={[9.7, 0.08, 0.08]} />
              <meshBasicMaterial color={idx % 2 === 0 ? "#38BDF8" : "#F472B6"} />
            </mesh>
          </group>
        ))}

        {/* 空间悬浮微粒 */}
        {stars.map((s, idx) => (
          <mesh key={idx} position={[s.x, s.y + Math.sin(frame * 0.05 + idx) * 0.15, s.z]}>
            <octahedronGeometry args={[0.045, 0]} />
            <meshBasicMaterial color={idx % 2 === 0 ? "#7DD3FC" : "#F472B6"} />
          </mesh>
        ))}

        {/* 中央主巨幕 + 两侧斜角副屏 */}
        <ScreenPanel3D url={urls[0]} position={[0, 0.25, 0]} size={[4.3, 2.42]} accent="#38BDF8" />
        <ScreenPanel3D url={urls[1] || urls[0]} position={[-3.9, 0.25, 2.1]} rotation={[0, 0.55, 0]} size={[2.7, 1.52]} accent="#C084FC" />
        <ScreenPanel3D url={urls[2] || urls[0]} position={[3.9, 0.25, 2.1]} rotation={[0, -0.55, 0]} size={[2.7, 1.52]} accent="#34D399" />
      </ThreeCanvas>

      {/* 顶部电影宽银幕黑金字幕条（不遮挡中央巨幕） */}
      <div
        style={{
          position: "absolute",
          top: height * 0.045,
          left: width * 0.055,
          opacity: titleIn,
          transform: `translateY(${interpolate(titleIn, [0, 1], [-18, 0])}px)`,
          zIndex: 10,
          pointerEvents: "none",
        }}
      >
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#38BDF8", letterSpacing: 2.5, fontWeight: 700 }}>{subline}</div>
        <div style={{ fontSize: Math.round(height * 0.042), fontWeight: 900, color: "#F8FAFC", textShadow: "0 4px 20px rgba(0,0,0,0.8)" }}>{headline}</div>
      </div>
    </AbsoluteFill>
  );
};
