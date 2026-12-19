/**
 * GLTFModelActor: 通用 GLTF/GLB 高精 3D 模型加载器
 * 基于 @react-three/drei useGLTF (MIT)，自动包围盒归一化居中，支持一键覆写高级 PBR 材质。
 */
import React, { useMemo } from "react";
import * as THREE from "three";
import { useGLTF } from "@react-three/drei";
import { staticFile } from "remotion";
import { PbrMaterial, type PbrMaterialPreset } from "./PbrMaterials";

export interface GLTFModelActorProps {
  /** 传内置文件名（如 "DamagedHelmet.glb"）或完整 http(s)/file URL */
  src: string;
  targetSize?: number;
  position?: [number, number, number];
  rotation?: [number, number, number];
  materialOverride?: PbrMaterialPreset;
  overrideColor?: string;
}

export const GLTFModelActor: React.FC<GLTFModelActorProps> = ({
  src,
  targetSize = 2.4,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  materialOverride,
  overrideColor,
}) => {
  const resolvedUrl =
    src.startsWith("http://") || src.startsWith("https://") || src.startsWith("data:")
      ? src
      : staticFile(src.startsWith("studio3d/") ? src : `studio3d/${src}`);

  const gltf = useGLTF(resolvedUrl);

  const { clonedScene, meshes, scale, offset } = useMemo(() => {
    const root = gltf.scene.clone(true);
    const box = new THREE.Box3().setFromObject(root);
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();
    box.getSize(size);
    box.getCenter(center);
    const maxDim = Math.max(size.x, size.y, size.z, 0.001);
    const sc = targetSize / maxDim;

    const extracted: THREE.Mesh[] = [];
    root.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        m.castShadow = true;
        m.receiveShadow = true;
        extracted.push(m);
      }
    });
    return {
      clonedScene: root,
      meshes: extracted,
      scale: sc,
      offset: new THREE.Vector3(-center.x * sc, -center.y * sc, -center.z * sc),
    };
  }, [gltf.scene, targetSize]);

  if (materialOverride && meshes.length > 0) {
    return (
      <group position={position} rotation={rotation}>
        <group position={[offset.x, offset.y, offset.z]} scale={scale}>
          {meshes.map((m, idx) => (
            <mesh key={idx} geometry={m.geometry} position={m.position} rotation={m.rotation} scale={m.scale}>
              <PbrMaterial preset={materialOverride} color={overrideColor} />
            </mesh>
          ))}
        </group>
      </group>
    );
  }

  return (
    <group position={position} rotation={rotation}>
      <primitive object={clonedScene} position={[offset.x, offset.y, offset.z]} scale={scale} />
    </group>
  );
};
