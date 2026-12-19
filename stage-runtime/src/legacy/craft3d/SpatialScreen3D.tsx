/**
 * WebGL 3D 空间全息屏幕平面（SpatialScreen3D）。
 * 将用户产品截图加载为 THREE.Texture 悬浮在真三维空间中：
 * - 零网页浏览器外壳、零底部 SaaS 说明卡片
 * - 发光 HDR 边框、四角光学瞄准准星、动态 GLSL 全息扫描线
 * - 3D 空间悬浮 HUD 遥测引线（指向目标交互点）与脉冲目标环
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { Line } from "@react-three/drei";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface SpatialScreen3DProps {
  imageDataUrl?: string;
  accentColor?: string;
  width3d?: number;
  height3d?: number;
  focusX?: number; // 0..1
  focusY?: number; // 0..1
  showTelemetryLead?: boolean;
  position?: [number, number, number];
  rotation?: [number, number, number];
}

const HOLO_SCAN_VERT = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const HOLO_SCAN_FRAG = /* glsl */ `
  uniform float uTime;
  uniform vec3 uAccent;
  varying vec2 vUv;

  void main() {
    // 细密全息水平扫描线
    float scan = sin(vUv.y * 220.0 - uTime * 8.0) * 0.5 + 0.5;
    // 高能斜向光束掠过
    float sweepPos = mod(uTime * 0.72, 1.8) - 0.4;
    float diag = (vUv.x * 0.7 + vUv.y * 0.3);
    float sweep = exp(-pow((diag - sweepPos) * 9.0, 2.0));
    // 边缘菲涅尔发光
    float borderX = smoothstep(0.45, 0.5, abs(vUv.x - 0.5));
    float borderY = smoothstep(0.45, 0.5, abs(vUv.y - 0.5));
    float rim = max(borderX, borderY);

    vec3 col = uAccent * (scan * 0.08 + sweep * 1.45 + rim * 1.9);
    float alpha = clamp(scan * 0.06 + sweep * 0.36 + rim * 0.72, 0.0, 0.85);
    gl_FragColor = vec4(col, alpha);
  }
`;

export const SpatialScreen3D: React.FC<SpatialScreen3DProps> = ({
  imageDataUrl,
  accentColor = "#38BDF8",
  width3d = 4.6,
  height3d = 2.75,
  focusX = 0.52,
  focusY = 0.48,
  showTelemetryLead = true,
  position = [0, 0.15, 0],
  rotation = [0, 0, 0],
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / Math.max(1, fps);

  const reveal = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 86, mass: 1.0 },
  });

  // 同步/安全加载 DataURL 为 THREE.Texture
  const texture = useMemo(() => {
    if (!imageDataUrl) return null;
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.src = imageDataUrl;
    const tex = new THREE.Texture(img);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    img.onload = () => {
      tex.needsUpdate = true;
    };
    if (img.complete) {
      tex.needsUpdate = true;
    }
    return tex;
  }, [imageDataUrl]);

  const holoMat = useMemo(() => {
    return new THREE.ShaderMaterial({
      vertexShader: HOLO_SCAN_VERT,
      fragmentShader: HOLO_SCAN_FRAG,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uAccent: { value: new THREE.Color(accentColor) },
      },
    });
  }, [accentColor]);
  holoMat.uniforms.uTime.value = t;

  const hw = width3d / 2;
  const hh = height3d / 2;
  const framePoints: [number, number, number][] = [
    [-hw - 0.06, -hh - 0.06, 0.03],
    [hw + 0.06, -hh - 0.06, 0.03],
    [hw + 0.06, hh + 0.06, 0.03],
    [-hw - 0.06, hh + 0.06, 0.03],
    [-hw - 0.06, -hh - 0.06, 0.03],
  ];

  // 3D 空间 HUD 遥测引线锚点（位于屏幕表面焦点并向三维前方折出）
  const fx = (focusX - 0.5) * width3d;
  const fy = (0.5 - focusY) * height3d;
  const leadPts: [number, number, number][] = [
    [fx, fy, 0.06],
    [fx + 0.55, fy + 0.55, 0.55],
    [fx + 1.45, fy + 0.55, 0.55],
  ];
  const pulse = 1.0 + Math.sin(t * 6.0) * 0.28;

  const scaleVal = interpolate(reveal, [0, 1], [0.84, 1.0]);
  const floatY = Math.sin(t * 1.8) * 0.07;

  return (
    <group
      position={[position[0], position[1] + floatY, position[2]]}
      rotation={rotation}
      scale={[scaleVal, scaleVal, scaleVal]}
    >
      {/* 背部空间能量投影背板 */}
      <mesh position={[0, 0, -0.08]}>
        <planeGeometry args={[width3d + 0.34, height3d + 0.34]} />
        <meshBasicMaterial
          color={accentColor}
          transparent
          opacity={0.14}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </mesh>

      {/* 核心产品界面纹理平面（无浏览器外壳） */}
      <mesh position={[0, 0, 0]}>
        <planeGeometry args={[width3d, height3d]} />
        {texture ? (
          <meshBasicMaterial map={texture} toneMapped={false} />
        ) : (
          <meshBasicMaterial color="#1E293B" />
        )}
      </mesh>

      {/* 全息扫描线与掠光覆盖层 */}
      <mesh position={[0, 0, 0.02]} material={holoMat}>
        <planeGeometry args={[width3d, height3d]} />
      </mesh>

      {/* HDR 发光外框线 */}
      <Line points={framePoints} color={accentColor} lineWidth={2.5} transparent opacity={0.92} />

      {/* 四角 3D 光学准星支架 */}
      {[
        [-1, -1],
        [1, -1],
        [1, 1],
        [-1, 1],
      ].map(([sx, sy], idx) => (
        <group key={`bracket-${idx}`} position={[sx * (hw + 0.14), sy * (hh + 0.14), 0.08]}>
          <mesh>
            <boxGeometry args={[0.26, 0.03, 0.03]} />
            <meshBasicMaterial color={new THREE.Color(accentColor).multiplyScalar(2.2)} toneMapped={false} />
          </mesh>
          <mesh>
            <boxGeometry args={[0.03, 0.26, 0.03]} />
            <meshBasicMaterial color={new THREE.Color(accentColor).multiplyScalar(2.2)} toneMapped={false} />
          </mesh>
        </group>
      ))}

      {/* 3D 空间悬浮 HUD 遥测引线与目标锁定脉冲环 */}
      {showTelemetryLead ? (
        <group>
          <Line points={leadPts} color="#FFFFFF" lineWidth={2} transparent opacity={0.9} />
          <mesh position={[fx, fy, 0.08]} scale={[pulse, pulse, 1]}>
            <ringGeometry args={[0.14, 0.2, 32]} />
            <meshBasicMaterial
              color={new THREE.Color(accentColor).multiplyScalar(2.5)}
              side={THREE.DoubleSide}
              toneMapped={false}
            />
          </mesh>
          <mesh position={[fx, fy, 0.09]}>
            <sphereGeometry args={[0.05, 12, 12]} />
            <meshBasicMaterial color={new THREE.Color("#FFFFFF").multiplyScalar(2.4)} toneMapped={false} />
          </mesh>
          <mesh position={leadPts[2]}>
            <sphereGeometry args={[0.045, 10, 10]} />
            <meshBasicMaterial color={new THREE.Color(accentColor).multiplyScalar(2.4)} toneMapped={false} />
          </mesh>
        </group>
      ) : null}
    </group>
  );
};
