import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { interpolate, registerFrameTick, spring, useVideoConfig } from "../../bridge/remotion-shim";
import { LookDevHost } from "../core/graphics/LookDevHost";
import { PbrMaterial } from "../core/graphics/PbrMaterials";

const VOXEL_BLOCKS: Array<{ pos: [number, number, number]; color: string; delay: number }> = [
  { pos: [-1.4, 0.55, -0.6], color: "#38bdf8", delay: 0 },
  { pos: [0.0, 0.55, -0.6], color: "#818cf8", delay: 3 },
  { pos: [1.4, 0.55, -0.6], color: "#34d399", delay: 6 },
  { pos: [-0.7, 1.6, 0.2], color: "#f59e0b", delay: 9 },
  { pos: [0.7, 1.6, 0.2], color: "#fb7185", delay: 12 },
  { pos: [0.0, 2.65, 0.0], color: "#f8fafc", delay: 15 },
];

const ImperativeSpikeController: React.FC<{
  fps: number;
  meshRefs: React.MutableRefObject<Array<THREE.Mesh | null>>;
}> = ({ fps, meshRefs }) => {
  const { camera, scene } = useThree();

  useEffect(() => {
    const updateAt = (timeSec: number) => {
      const frame = timeSec * fps;
      const angle = interpolate(frame, [0, fps * 2], [-0.45, 0.55], { extrapolateRight: "clamp" });
      const radius = 7.4;
      camera.position.set(Math.sin(angle) * radius, 3.6, Math.cos(angle) * radius);
      camera.lookAt(0, 1.2, 0);
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld(true);

      VOXEL_BLOCKS.forEach((blk, idx) => {
        const mesh = meshRefs.current[idx];
        if (!mesh) return;
        const drop = spring({
          frame,
          fps,
          delay: blk.delay,
          config: { damping: 14, stiffness: 120, overshootClamping: true },
        });
        const y = interpolate(drop, [0, 1], [blk.pos[1] + 4.5, blk.pos[1]]);
        const rotY = interpolate(frame, [0, fps * 2], [0, Math.PI * 0.6 + idx * 0.2]);
        mesh.position.set(blk.pos[0], y, blk.pos[2]);
        mesh.rotation.set(0, rotY, 0);
      });
      scene.updateMatrixWorld(true);
    };

    updateAt(0);
    return registerFrameTick(updateAt);
  }, [camera, scene, fps, meshRefs]);

  return null;
};

export const VoxelSpike3D: React.FC = () => {
  const { fps, width, height } = useVideoConfig();
  const meshRefs = useRef<Array<THREE.Mesh | null>>([]);

  return (
    <LookDevHost pipeline="industrial_pbr" width={width} height={height} camera={{ fov: 36, near: 0.1, far: 100 }}>
      <ImperativeSpikeController fps={fps} meshRefs={meshRefs} />
      {VOXEL_BLOCKS.map((blk, idx) => (
        <mesh
          key={idx}
          ref={(el) => {
            meshRefs.current[idx] = el;
          }}
          position={[blk.pos[0], blk.pos[1], blk.pos[2]]}
          castShadow
          receiveShadow
        >
          <boxGeometry args={[1.05, 1.05, 1.05]} />
          <PbrMaterial preset={idx % 2 === 0 ? "brushed_titanium" : "iridescent_holo"} color={blk.color} />
        </mesh>
      ))}
    </LookDevHost>
  );
};
