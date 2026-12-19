/**
 * LookDevHost（控制反转全局唯一 3D 渲染宿主容器）：
 * 垄断 WebGL <Canvas>、HDRI Environment + Lightformer 反射棚、2048 紧致软阴影、
 * ContactShadows 接地阴影、EffectComposer(multisampling=4) 抗锯齿后处理与大气雾效。
 * 任何业务 3D 舞台只向此容器注入纯实体与相机逻辑，严禁私建 <Canvas> 或裸灯光。
 */

import React, { useEffect } from "react";
import * as THREE from "three";
import { Canvas, useThree } from "@react-three/fiber";
import { ContactShadows, Environment, Lightformer } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { registerR3FFlusher, useVideoConfig } from "../../../bridge/remotion-shim";

export type LookdevPipelineKind =
  | "industrial_pbr"
  | "toon_anime"
  | "blueprint_wireframe"
  | "pixel_3d"
  | "sharp_2d";

export interface LookDevHostProps {
  pipeline: LookdevPipelineKind;
  background?: string;
  width?: number;
  height?: number;
  camera?: Record<string, unknown>;
  children?: React.ReactNode;
}

const LookDevSyncDriver: React.FC = () => {
  const { gl, scene, camera, invalidate } = useThree();
  useEffect(() => {
    const flush = () => {
      scene.updateMatrixWorld(true);
      camera.updateProjectionMatrix();
      invalidate();
      gl.render(scene, camera);
    };
    const unregister = registerR3FFlusher(flush);
    flush();
    return unregister;
  }, [gl, scene, camera, invalidate]);
  return null;
};

export const LookDevHost: React.FC<LookDevHostProps> = ({
  pipeline,
  background,
  width,
  height,
  camera,
  children,
}) => {
  const cfg = useVideoConfig();
  const w = width ?? cfg.width;
  const h = height ?? cfg.height;

  const isToon = pipeline === "toon_anime";
  const isBlueprint = pipeline === "blueprint_wireframe";
  const bgHex =
    background ||
    (isToon ? "#2b1d42" : isBlueprint ? "#061529" : "#090e18");

  return (
    <div style={{ width: w, height: h, position: "relative", overflow: "hidden" }}>
      <Canvas
        frameloop="demand"
        dpr={1}
        shadows="percentage"
        camera={(camera as never) || { fov: 36, near: 0.1, far: 150, position: [0, 3.6, 8.2] }}
        gl={{
          antialias: false,
          alpha: false,
          preserveDrawingBuffer: true,
          powerPreference: "high-performance",
          toneMapping: THREE.ACESFilmicToneMapping,
          toneMappingExposure: isToon ? 1.12 : 1.05,
        }}
        style={{ width: "100%", height: "100%", display: "block" }}
      >
        <LookDevSyncDriver />
        <color attach="background" args={[bgHex]} />
        <fogExp2 attach="fog" args={[bgHex, isBlueprint ? 0.022 : 0.018]} />

        {/* 强制 HDRI IBL 商业棚拍反射灯箱（彻底杜绝塑料纯色裸模） */}
        <Environment resolution={256} frames={1} environmentIntensity={isToon ? 1.35 : 1.25}>
          <group>
            {isToon ? (
              <>
                <Lightformer form="circle" intensity={4.6} color="#fff1f2" position={[5, 7, 5]} scale={[7, 7, 1]} target={[0, 0, 0]} />
                <Lightformer form="rect" intensity={3.2} color="#fbcfe8" position={[-7, 3, 4]} scale={[8, 5, 1]} target={[0, 0, 0]} />
                <Lightformer form="rect" intensity={2.8} color="#fde68a" position={[7, 2, -3]} scale={[6, 6, 1]} target={[0, 0, 0]} />
                <Lightformer form="ring" intensity={2.0} color="#c4b5fd" position={[0, -4, 2]} scale={[10, 10, 1]} target={[0, 0, 0]} />
              </>
            ) : isBlueprint ? (
              <>
                <Lightformer form="rect" intensity={4.2} color="#38bdf8" position={[0, 8, 4]} scale={[12, 4, 1]} target={[0, 0, 0]} />
                <Lightformer form="rect" intensity={3.0} color="#818cf8" position={[-8, 3, 2]} scale={[6, 8, 1]} target={[0, 0, 0]} />
                <Lightformer form="ring" intensity={2.2} color="#bae6fd" position={[6, 4, -5]} scale={[8, 8, 1]} target={[0, 0, 0]} />
              </>
            ) : (
              <>
                <Lightformer form="rect" intensity={4.2} color="#ffffff" position={[0, 8, 3]} scale={[12, 5, 1]} target={[0, 0, 0]} />
                <Lightformer form="rect" intensity={3.2} color="#7dd3fc" position={[-8, 3, 4]} scale={[6, 8, 1]} target={[0, 0, 0]} />
                <Lightformer form="rect" intensity={2.8} color="#c4b5fd" position={[8, 2, -2]} scale={[6, 8, 1]} target={[0, 0, 0]} />
                <Lightformer form="ring" intensity={2.0} color="#f8fafc" position={[0, -5, 4]} scale={[10, 10, 1]} target={[0, 0, 0]} />
              </>
            )}
          </group>
        </Environment>

        {/* 紧致 2048 软阴影主光 + 轮廓冷暖补光 */}
        <hemisphereLight
          args={[isToon ? "#fce7f3" : "#dbeafe", isToon ? "#3b1d5e" : "#0f172a", isToon ? 0.65 : 0.42]}
        />
        <directionalLight
          position={[6, 11, 7]}
          intensity={isToon ? 2.0 : 2.35}
          color={isToon ? "#fff7ed" : "#f8fafc"}
          castShadow={!isBlueprint}
          shadow-mapSize-width={2048}
          shadow-mapSize-height={2048}
          shadow-camera-left={-9}
          shadow-camera-right={9}
          shadow-camera-top={9}
          shadow-camera-bottom={-9}
          shadow-camera-near={1}
          shadow-camera-far={32}
          shadow-bias={-0.0004}
          shadow-normalBias={0.025}
        />
        <directionalLight
          position={[-7, 5, -6]}
          intensity={isToon ? 1.1 : 0.95}
          color={isToon ? "#f472b6" : "#38bdf8"}
        />

        {/* 地面与接地软阴影 */}
        {isBlueprint ? (
          <gridHelper args={[36, 36, "#38bdf8", "#0c4a6e"]} position={[0, 0.01, 0]} />
        ) : (
          <>
            <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
              <planeGeometry args={[52, 52]} />
              <meshPhysicalMaterial
                color={isToon ? "#362254" : "#0e1524"}
                roughness={isToon ? 0.48 : 0.34}
                metalness={isToon ? 0.08 : 0.38}
                clearcoat={0.35}
                clearcoatRoughness={0.28}
                envMapIntensity={1.15}
              />
            </mesh>
            <ContactShadows
              position={[0, 0.015, 0]}
              opacity={0.55}
              scale={18}
              blur={2.2}
              far={6}
              frames={1}
              resolution={512}
              color={isToon ? "#1a0b2e" : "#020617"}
            />
          </>
        )}

        {children}

        {/* 真 WebGL2 MSAA 抗锯齿 + 防过曝克制 Bloom + 轻度电影暗角 */}
        <EffectComposer multisampling={4}>
          <Bloom
            mipmapBlur
            luminanceThreshold={0.92}
            intensity={isBlueprint ? 0.55 : 0.32}
            radius={0.62}
          />
          <Vignette eskil={false} offset={0.28} darkness={isToon ? 0.25 : 0.42} />
        </EffectComposer>
      </Canvas>
    </div>
  );
};
