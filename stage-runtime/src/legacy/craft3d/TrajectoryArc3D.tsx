/**
 * 3D 空间发光贝塞尔飞线 / 大圆航迹弧线（TrajectoryArc3D）。
 * 渲染多条空间弧线轨道、沿路径高速流动的 HDR 发光粒子束与端点双层脉动光环。
 */

import React, { useMemo } from "react";
import * as THREE from "three";
import { useCurrentFrame, useVideoConfig } from "remotion";

export interface ArcRouteDef {
  start: [number, number, number];
  end: [number, number, number];
  apexHeight?: number;
  color?: string;
}

export interface TrajectoryArc3DProps {
  accentColor?: string;
  secondaryColor?: string;
  routes?: ArcRouteDef[];
}

const DEFAULT_ROUTES: ArcRouteDef[] = [
  { start: [-4.6, -1.5, 2.8], end: [4.2, -1.2, -2.6], apexHeight: 3.6, color: "#38BDF8" },
  { start: [-3.2, -1.6, -3.4], end: [3.8, -1.4, 2.4], apexHeight: 3.1, color: "#818CF8" },
  { start: [0.2, -1.7, 4.4], end: [-2.4, -1.3, -4.0], apexHeight: 4.0, color: "#22D3EE" },
  { start: [4.6, -1.5, 0.6], end: [-4.4, -1.4, -0.8], apexHeight: 2.9, color: "#38BDF8" },
  { start: [-1.5, -1.6, 3.6], end: [2.8, -1.3, -3.6], apexHeight: 3.4, color: "#A78BFA" },
];

export const TrajectoryArc3D: React.FC<TrajectoryArc3DProps> = ({
  accentColor = "#38BDF8",
  secondaryColor = "#818CF8",
  routes = DEFAULT_ROUTES,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / Math.max(1, fps);

  const builtRoutes = useMemo(() => {
    return routes.map((r, idx) => {
      const p0 = new THREE.Vector3(...r.start);
      const p2 = new THREE.Vector3(...r.end);
      const mid = new THREE.Vector3().addVectors(p0, p2).multiplyScalar(0.5);
      mid.y += r.apexHeight ?? 3.2;
      const curve = new THREE.QuadraticBezierCurve3(p0, mid, p2);
      const tubeGeo = new THREE.TubeGeometry(curve, 64, 0.026, 8, false);
      const col = r.color || (idx % 2 === 0 ? accentColor : secondaryColor);
      return { curve, tubeGeo, p0, p2, col, idx };
    });
  }, [routes, accentColor, secondaryColor]);

  return (
    <group>
      {builtRoutes.map(({ curve, tubeGeo, p0, p2, col, idx }) => {
        // 每条航迹上有 3 束高速追踪流光粒子
        const tracers = [0, 0.33, 0.66].map((phase, ti) => {
          const u = (t * (0.48 + idx * 0.06) + phase + idx * 0.17) % 1.0;
          const pos = curve.getPoint(u);
          const trailPos = curve.getPoint(Math.max(0, u - 0.04));
          return { pos, trailPos, ti };
        });

        const pulseScale = 1.0 + Math.sin(t * 4.5 + idx * 1.4) * 0.32;

        return (
          <group key={`arc-${idx}`}>
            {/* 发光航迹主体管线 */}
            <mesh geometry={tubeGeo}>
              <meshBasicMaterial
                color={col}
                transparent
                opacity={0.48}
                blending={THREE.AdditiveBlending}
                depthWrite={false}
              />
            </mesh>

            {/* 高能 HDR 飞线流光粒子束（toneMapped=false 触发强 Bloom） */}
            {tracers.map(({ pos, trailPos, ti }) => (
              <group key={`tr-${idx}-${ti}`}>
                <mesh position={pos}>
                  <sphereGeometry args={[0.095, 12, 12]} />
                  <meshBasicMaterial
                    color={new THREE.Color(col).multiplyScalar(2.8)}
                    toneMapped={false}
                  />
                </mesh>
                <mesh position={trailPos}>
                  <sphereGeometry args={[0.055, 10, 10]} />
                  <meshBasicMaterial
                    color={new THREE.Color(col).multiplyScalar(1.7)}
                    transparent
                    opacity={0.75}
                    toneMapped={false}
                  />
                </mesh>
              </group>
            ))}

            {/* 起点与终点 3D 脉冲光环 */}
            {[p0, p2].map((pt, pi) => (
              <group key={`ep-${idx}-${pi}`} position={pt}>
                <mesh rotation={[-Math.PI / 2, 0, 0]} scale={[pulseScale, pulseScale, 1]}>
                  <ringGeometry args={[0.16, 0.24, 32]} />
                  <meshBasicMaterial
                    color={new THREE.Color(col).multiplyScalar(2.0)}
                    side={THREE.DoubleSide}
                    transparent
                    opacity={0.85}
                    toneMapped={false}
                  />
                </mesh>
                <mesh>
                  <sphereGeometry args={[0.075, 12, 12]} />
                  <meshBasicMaterial color={new THREE.Color("#FFFFFF").multiplyScalar(2.2)} toneMapped={false} />
                </mesh>
              </group>
            ))}
          </group>
        );
      })}
    </group>
  );
};
