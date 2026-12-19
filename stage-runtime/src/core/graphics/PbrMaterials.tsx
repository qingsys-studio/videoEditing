/**
 * PbrMaterials: 5 套商业影视级 PBR 材质预设组件
 * 基于 @react-three/drei MeshTransmissionMaterial (MIT) 与 Three.js MeshPhysicalMaterial。
 */
import React from "react";
import { MeshTransmissionMaterial } from "@react-three/drei";

export type PbrMaterialPreset =
  | "frosted_glass"
  | "liquid_crystal"
  | "brushed_titanium"
  | "iridescent_holo"
  | "obsidian_ceramic";

export interface PbrMaterialProps {
  preset?: PbrMaterialPreset;
  color?: string;
  emissive?: string;
  emissiveIntensity?: number;
  roughnessOverride?: number;
}

export const PbrMaterial: React.FC<PbrMaterialProps> = ({
  preset = "frosted_glass",
  color,
  emissive = "#000000",
  emissiveIntensity = 0,
  roughnessOverride,
}) => {
  if (preset === "frosted_glass") {
    return (
      <MeshTransmissionMaterial
        resolution={256}
        samples={8}
        transmission={0.96}
        roughness={roughnessOverride ?? 0.14}
        thickness={1.4}
        ior={1.48}
        chromaticAberration={0.045}
        anisotropy={0.18}
        distortion={0.08}
        distortionScale={0.35}
        color={color || "#e0f2fe"}
      />
    );
  }

  if (preset === "liquid_crystal") {
    return (
      <MeshTransmissionMaterial
        resolution={256}
        samples={8}
        transmission={1.0}
        roughness={roughnessOverride ?? 0.03}
        thickness={2.2}
        ior={1.68}
        chromaticAberration={0.12}
        anisotropy={0.25}
        distortion={0.22}
        distortionScale={0.5}
        color={color || "#f0f9ff"}
      />
    );
  }

  if (preset === "brushed_titanium") {
    return (
      <meshPhysicalMaterial
        color={color || "#cbd5e1"}
        metalness={0.94}
        roughness={roughnessOverride ?? 0.22}
        clearcoat={0.35}
        clearcoatRoughness={0.2}
        envMapIntensity={1.55}
        emissive={emissive}
        emissiveIntensity={emissiveIntensity}
      />
    );
  }

  if (preset === "iridescent_holo") {
    return (
      <meshPhysicalMaterial
        color={color || "#e2e8f0"}
        metalness={0.78}
        roughness={roughnessOverride ?? 0.12}
        iridescence={1.0}
        iridescenceIOR={1.45}
        iridescenceThicknessRange={[180, 560]}
        clearcoat={1.0}
        clearcoatRoughness={0.08}
        envMapIntensity={1.7}
        emissive={emissive}
        emissiveIntensity={emissiveIntensity}
      />
    );
  }

  // obsidian_ceramic
  return (
    <meshPhysicalMaterial
      color={color || "#0f172a"}
      metalness={0.25}
      roughness={roughnessOverride ?? 0.08}
      clearcoat={1.0}
      clearcoatRoughness={0.04}
      reflectivity={0.95}
      envMapIntensity={1.6}
      emissive={emissive}
      emissiveIntensity={emissiveIntensity}
    />
  );
};
