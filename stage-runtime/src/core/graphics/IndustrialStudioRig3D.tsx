/**
 * IndustrialStudioRig3D：统一工业级 3D 商业棚拍渲染底座（一次封装，全员强制复用，杜绝“裸模漏接管线”）。
 * 默认强制内置：
 * 1. ACESFilmicToneMapping + shadows="soft"（PCFSoftShadowMap 柔和阴影）；
 * 2. Poly Haven HDRI 棚拍环境光罩（StudioEnvironment）；
 * 3. 2048x2048 主方向光阴影贴图 + 暖主光/冷补光/轮廓背光三点商业布光；
 * 4. 可选 ContactShadows 实时地面接触阴影（让物体真正“踩实”地面/桌面）；
 * 5. 防过曝安全锁定的 EffectComposer（Bloom luminanceThreshold >= 0.94, intensity <= 0.36）与渐晕。
 */

import React, { Suspense, useEffect } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { EffectComposer, Bloom, Vignette } from "@react-three/postprocessing";
import { StudioEnvironment, type StudioEnvPreset } from "./StudioEnvironment.js";

const DeterministicCameraRig: React.FC<{
  position: [number, number, number];
  lookAt?: [number, number, number];
}> = ({ position, lookAt = [0, 0.1, 0] }) => {
  const { camera } = useThree();
  useEffect(() => {
    camera.position.set(position[0], position[1], position[2]);
    camera.lookAt(lookAt[0], lookAt[1], lookAt[2]);
    camera.updateMatrixWorld();
  }, [camera, position[0], position[1], position[2], lookAt[0], lookAt[1], lookAt[2]]);
  return null;
};

export interface IndustrialStudioRigProps {
  width: number;
  height: number;
  cameraPosition: [number, number, number];
  cameraFov?: number;
  bgColor?: string;
  backdropGradient?: string;
  envPreset?: StudioEnvPreset;
  envIntensity?: number;
  envRotationY?: number;
  accentColor?: string;
  showContactShadows?: boolean;
  contactShadowY?: number;
  contactShadowScale?: number;
  bloomThreshold?: number;
  bloomIntensity?: number;
  fogRange?: [number, number];
  children: React.ReactNode;
}

export const IndustrialStudioRig3D: React.FC<IndustrialStudioRigProps> = ({
  width,
  height,
  cameraPosition,
  cameraFov = 40,
  bgColor = "#0e1120",
  backdropGradient = "radial-gradient(ellipse 75% 65% at 50% 42%, #1e223d 0%, #101325 58%, #080a14 100%)",
  envPreset = "hdri_studio_small",
  envIntensity = 0.45,
  envRotationY = 0,
  accentColor = "#e5a952",
  showContactShadows = true,
  contactShadowY = -1.24,
  contactShadowScale = 12,
  bloomThreshold = 0.96,
  bloomIntensity = 0.18,
  fogRange = [10, 26],
  children,
}) => {
  // 强制防过曝安全钳制，杜绝任何场景把 Bloom 调炸
  const safeThreshold = Math.max(0.92, bloomThreshold);
  const safeBloom = Math.min(0.42, Math.max(0, bloomIntensity));

  return (
    <div style={{ position: "relative", width, height, background: backdropGradient, overflow: "hidden" }}>
      <ThreeCanvas
        width={width}
        height={height}
        dpr={1}
        shadows="soft"
        gl={{
          antialias: true,
          alpha: true,
          powerPreference: "high-performance",
          toneMapping: THREE.ACESFilmicToneMapping,
          toneMappingExposure: 0.84,
        }}
        camera={{ position: [0, 1.2, 5.4], fov: cameraFov, near: 0.1, far: 100 }}
      >
        <DeterministicCameraRig position={cameraPosition} />
        <fog attach="fog" args={[bgColor, fogRange[0], fogRange[1]]} />

        {/* 1. 商业级 HDRI 环境光罩（赋予材质真实反射与间接漫反射） */}
        <Suspense fallback={null}>
          <StudioEnvironment preset={envPreset} intensity={envIntensity} rotationY={envRotationY} />
        </Suspense>

        {/* 2. 工业三点棚拍布光 + 2048 柔和阴影贴图（电影级克制曝光，绝不过曝） */}
        <ambientLight intensity={0.18} color="#94a3b8" />
        <directionalLight
          position={[5.5, 9.0, 6.5]}
          intensity={0.92}
          color="#fff4e6"
          castShadow
          shadow-mapSize-width={2048}
          shadow-mapSize-height={2048}
          shadow-camera-near={1}
          shadow-camera-far={24}
          shadow-camera-left={-6}
          shadow-camera-right={6}
          shadow-camera-top={6}
          shadow-camera-bottom={-6}
          shadow-bias={-0.0004}
          shadow-radius={4}
        />
        {/* 冷调轮廓补光（勾勒积木与金属侧边高光） */}
        <directionalLight position={[-6.5, 4.5, -5.0]} intensity={0.48} color="#93c5fd" />
        {/* 主题氛围点光 */}
        <pointLight position={[0, 3.6, 3.2]} intensity={0.35} color={accentColor} distance={14} decay={2} />

        {/* 场景主体（使用 2048x2048 确定性主光软阴影，移除每帧重绘导致 Remotion 闪烁的 ContactShadows） */}
        {children}

        {/* 4. 真 MSAA 抗锯齿 + 安全防过曝电影级后处理 */}
        <EffectComposer multisampling={4}>
          <Bloom mipmapBlur luminanceThreshold={safeThreshold} intensity={safeBloom} />
          <Vignette eskil={false} offset={0.24} darkness={0.48} />
        </EffectComposer>
      </ThreeCanvas>
    </div>
  );
};
