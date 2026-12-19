/**
 * StudioEnvironment: HDRI 环境光罩与程序化商业棚拍灯箱
 * 基于 @react-three/drei (MIT) Environment + Lightformer，支持 Poly Haven CC0 .hdr 与自定义 HDRI。
 */
import React from "react";
import { Environment, Lightformer } from "@react-three/drei";
import { staticFile } from "remotion";

export type StudioEnvPreset =
  | "studio_softbox"
  | "neon_cyber_rim"
  | "warm_golden_hour"
  | "obsidian_luxury"
  | "hdri_studio_small"
  | "hdri_dawn"
  | "hdri_night";

export interface StudioEnvironmentProps {
  preset?: StudioEnvPreset;
  customHdriUrl?: string;
  intensity?: number;
  background?: boolean;
  rotationY?: number;
}

const BUILTIN_HDRI_MAP: Record<string, string> = {
  hdri_studio_small: "studio3d/studio_small_03_1k.hdr",
  hdri_dawn: "studio3d/kiara_1_dawn_1k.hdr",
  hdri_night: "studio3d/moonless_golf_1k.hdr",
};

export const StudioEnvironment: React.FC<StudioEnvironmentProps> = ({
  preset = "studio_softbox",
  customHdriUrl,
  intensity = 1.15,
  background = false,
  rotationY = 0,
}) => {
  const hdriPath = customHdriUrl || (BUILTIN_HDRI_MAP[preset] ? staticFile(BUILTIN_HDRI_MAP[preset]) : "");

  if (hdriPath) {
    return (
      <Environment
        files={hdriPath}
        environmentIntensity={intensity}
        background={background}
        environmentRotation={[0, rotationY, 0]}
      />
    );
  }

  return (
    <Environment resolution={256} frames={1} environmentIntensity={intensity} background={background}>
      <group rotation={[0, rotationY, 0]}>
        {preset === "neon_cyber_rim" && (
          <>
            <Lightformer form="rect" intensity={4.5} color="#38bdf8" position={[-6, 4, 4]} scale={[8, 3, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={4.0} color="#ec4899" position={[6, -2, 3]} scale={[7, 3, 1]} target={[0, 0, 0]} />
            <Lightformer form="ring" intensity={3.2} color="#818cf8" position={[0, 7, -4]} scale={[9, 9, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={1.4} color="#e0f2fe" position={[0, 0, -8]} scale={[14, 14, 1]} target={[0, 0, 0]} />
          </>
        )}
        {preset === "warm_golden_hour" && (
          <>
            <Lightformer form="circle" intensity={5.0} color="#fde68a" position={[7, 5, 5]} scale={[6, 6, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={2.6} color="#fb923c" position={[-7, 2, 2]} scale={[10, 4, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={1.6} color="#fef3c7" position={[0, 8, -2]} scale={[12, 6, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={0.9} color="#7c2d12" position={[0, -6, 0]} scale={[14, 14, 1]} target={[0, 0, 0]} />
          </>
        )}
        {preset === "obsidian_luxury" && (
          <>
            <Lightformer form="rect" intensity={5.2} color="#fef08a" position={[0, 8, 2]} scale={[12, 1.4, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={3.2} color="#f59e0b" position={[-8, 1, 3]} scale={[2.5, 9, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={2.8} color="#94a3b8" position={[8, 2, -3]} scale={[3, 8, 1]} target={[0, 0, 0]} />
            <Lightformer form="ring" intensity={2.0} color="#ffffff" position={[0, -5, 4]} scale={[6, 6, 1]} target={[0, 0, 0]} />
          </>
        )}
        {(preset === "studio_softbox" || !["neon_cyber_rim", "warm_golden_hour", "obsidian_luxury"].includes(preset)) && (
          <>
            <Lightformer form="rect" intensity={3.8} color="#ffffff" position={[0, 7, 3]} scale={[11, 5, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={2.8} color="#bae6fd" position={[-7, 2, 4]} scale={[5, 8, 1]} target={[0, 0, 0]} />
            <Lightformer form="rect" intensity={2.6} color="#ddd6fe" position={[7, 1, 4]} scale={[5, 8, 1]} target={[0, 0, 0]} />
            <Lightformer form="ring" intensity={2.2} color="#f8fafc" position={[0, -5, -4]} scale={[10, 10, 1]} target={[0, 0, 0]} />
          </>
        )}
      </group>
    </Environment>
  );
};
