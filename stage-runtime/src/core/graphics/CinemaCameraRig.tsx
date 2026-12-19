/**
 * CinemaCameraRig: 6 种电影级物理运镜轨道
 * 基于 Three.js CatmullRomCurve3 样条曲线 + Remotion spring 阻尼，确保帧精确确定性渲染。
 */
import React, { useMemo } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export type CinemaCameraPreset =
  | "dolly_orbit"
  | "low_angle_hero"
  | "dolly_zoom"
  | "flythrough_spline"
  | "macro_focus"
  | "handheld_breath";

export interface CinemaCameraRigProps {
  preset?: CinemaCameraPreset;
  target?: [number, number, number];
  distance?: number;
  handheldIntensity?: number;
}

export const CinemaCameraRig: React.FC<CinemaCameraRigProps> = ({
  preset = "dolly_orbit",
  target = [0, 0, 0],
  distance = 5.4,
  handheldIntensity = 0.04,
}) => {
  const { camera } = useThree();
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const easeIn = spring({ frame, fps, config: { damping: 18, stiffness: 55, mass: 1.1 } });
  const t = frame / Math.max(1, fps);

  const spline = useMemo(
    () =>
      new THREE.CatmullRomCurve3([
        new THREE.Vector3(-distance * 0.9, distance * 0.35, distance * 1.25),
        new THREE.Vector3(-distance * 0.25, distance * 0.1, distance * 0.95),
        new THREE.Vector3(distance * 0.35, -distance * 0.08, distance * 0.8),
        new THREE.Vector3(distance * 0.72, distance * 0.22, distance * 0.92),
      ]),
    [distance]
  );

  const pos = new THREE.Vector3(0, 0, distance);
  const lookAt = new THREE.Vector3(target[0], target[1], target[2]);
  let fov = 42;

  if (preset === "dolly_orbit") {
    const angle = interpolate(progress, [0, 1], [-0.42, 0.48]);
    const r = interpolate(easeIn, [0, 1], [distance * 1.32, distance * 0.92]);
    pos.set(Math.sin(angle) * r, interpolate(progress, [0, 1], [0.55, -0.12]), Math.cos(angle) * r);
  } else if (preset === "low_angle_hero") {
    const angle = interpolate(progress, [0, 1], [-0.28, 0.32]);
    const r = interpolate(easeIn, [0, 1], [distance * 1.18, distance * 0.88]);
    pos.set(Math.sin(angle) * r, interpolate(progress, [0, 1], [-1.35, -0.45]), Math.cos(angle) * r);
    lookAt.y += 0.25;
    fov = 38;
  } else if (preset === "dolly_zoom") {
    // 希区柯克变焦：机位推进同时拉宽视野，主体尺寸稳定而背景透视剧烈拉伸
    const z = interpolate(progress, [0, 1], [distance * 1.45, distance * 0.72]);
    fov = interpolate(progress, [0, 1], [28, 58]);
    pos.set(Math.sin(t * 0.5) * 0.2, 0.12, z);
  } else if (preset === "flythrough_spline") {
    spline.getPointAt(progress, pos);
    fov = 46;
  } else if (preset === "macro_focus") {
    pos.set(
      interpolate(progress, [0, 1], [-1.2, 1.0]),
      interpolate(progress, [0, 1], [0.3, -0.15]),
      interpolate(easeIn, [0, 1], [distance * 0.9, distance * 0.68])
    );
    fov = 34;
  } else {
    // handheld_breath
    pos.set(0, 0.1, interpolate(progress, [0, 1], [distance * 1.05, distance * 0.95]));
  }

  // 电影摄影机低频呼吸微晃
  pos.x += Math.sin(t * 1.35) * handheldIntensity;
  pos.y += Math.cos(t * 0.95) * handheldIntensity * 0.75;

  camera.position.copy(pos);
  if ((camera as THREE.PerspectiveCamera).isPerspectiveCamera) {
    const pCam = camera as THREE.PerspectiveCamera;
    if (Math.abs(pCam.fov - fov) > 0.05) {
      pCam.fov = fov;
      pCam.updateProjectionMatrix();
    }
  }
  camera.lookAt(lookAt);

  return null;
};
