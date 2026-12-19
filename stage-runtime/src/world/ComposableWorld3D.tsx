import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { AbsoluteFill, interpolate, registerFrameTick, useVideoConfig } from "../../bridge/remotion-shim";
import { LookDevHost, LookdevPipelineKind } from "../core/graphics/LookDevHost";
import { PbrMaterial, PbrMaterialPreset } from "../core/graphics/PbrMaterials";
import { CurlParticleField } from "../core/graphics/CurlParticleField";

export interface WorldEntitySpec {
  id: string;
  actor_type: string;
  parent?: string | null;
  transform?: { pos?: [number, number, number]; rot?: [number, number, number]; scale?: [number, number, number] };
  props?: Record<string, unknown>;
}

export interface ComposableWorld3DProps {
  pipeline: LookdevPipelineKind;
  internalResolution?: [number, number];
  background?: string;
  entities: WorldEntitySpec[];
  steppedActorFps?: number | null;
  trajectory?: string;
  cutStartSec: number;
  cutEndSec: number;
}

/**
 * WP2 命令式同步场景控制器：
 * 严禁在每帧 useEffect 中修改相机或物体位置；全部在 registerFrameTick(timeSec) 回调内
 * 同步写入 Three.js 对象矩阵并显式 updateMatrixWorld(true)，根治 1 帧滞后与跳帧。
 */
const ImperativeWorldController: React.FC<{
  entities: WorldEntitySpec[];
  trajectory: string;
  cutStartSec: number;
  cutEndSec: number;
  meshRefs: React.MutableRefObject<Array<THREE.Mesh | null>>;
}> = ({ entities, trajectory, cutStartSec, cutEndSec, meshRefs }) => {
  const { camera, scene } = useThree();

  useEffect(() => {
    const updateAt = (timeSec: number) => {
      const span = Math.max(0.1, cutEndSec - cutStartSec);
      const progress = Math.min(1, Math.max(0, (timeSec - cutStartSec) / span));

      // 平滑 S 曲线阻尼运镜（全程真 30/60fps 丝滑无抽帧）
      const eased = progress < 0.5 ? 2 * progress * progress : 1 - Math.pow(-2 * progress + 2, 2) / 2;
      if (trajectory === "dolly_in") {
        const z = interpolate(eased, [0, 1], [11.2, 6.0], { extrapolateRight: "clamp" });
        camera.position.set(1.6, 3.5, z);
      } else if (trajectory === "pan_canvas") {
        const x = interpolate(eased, [0, 1], [-4.2, 4.2], { extrapolateRight: "clamp" });
        camera.position.set(x, 3.9, 8.6);
      } else {
        const angle = interpolate(progress, [0, 1], [-0.55, 0.65], { extrapolateRight: "clamp" });
        const radius = 8.2;
        camera.position.set(Math.sin(angle) * radius, 3.8, Math.cos(angle) * radius);
      }
      camera.lookAt(0, 1.15, 0);
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld(true);

      for (let idx = 0; idx < entities.length; idx++) {
        const mesh = meshRefs.current[idx];
        if (!mesh) continue;
        const ent = entities[idx];
        const p = ent.transform?.pos ?? [idx * 1.6 - (entities.length - 1) * 0.8, 0.85, 0];
        const r = ent.transform?.rot ?? [0, 0, 0];
        const anim = String(ent.props?.anim || "bob");

        let dy = 0;
        let dry = 0;
        if (anim === "bob") {
          dy = Math.sin(timeSec * 2.4 + idx * 0.9) * 0.22;
        } else if (anim === "launch") {
          dy = Math.max(0, timeSec - cutStartSec) * 1.25;
        } else if (anim === "spin") {
          dry = timeSec * 1.15;
        }

        mesh.position.set(p[0], p[1] + dy, p[2]);
        mesh.rotation.set(r[0], r[1] + dry, r[2]);
      }
      scene.updateMatrixWorld(true);
    };

    updateAt(cutStartSec);
    return registerFrameTick(updateAt);
  }, [camera, scene, entities, trajectory, cutStartSec, cutEndSec, meshRefs]);

  return null;
};

const EntityMaterial: React.FC<{ pipeline: LookdevPipelineKind; color: string; preset?: string; idx: number }> = ({
  pipeline,
  color,
  preset,
  idx,
}) => {
  if (pipeline === "blueprint_wireframe") {
    return (
      <meshPhysicalMaterial
        color={color || "#38bdf8"}
        emissive={color || "#38bdf8"}
        emissiveIntensity={0.65}
        wireframe
      />
    );
  }
  if (pipeline === "toon_anime") {
    return (
      <meshPhysicalMaterial
        color={color || "#f472b6"}
        roughness={0.26}
        metalness={0.05}
        clearcoat={0.85}
        clearcoatRoughness={0.16}
        envMapIntensity={1.25}
      />
    );
  }
  const pbrPool: PbrMaterialPreset[] = ["brushed_titanium", "obsidian_ceramic", "iridescent_holo", "frosted_glass"];
  const resolved = (preset as PbrMaterialPreset) || pbrPool[idx % pbrPool.length];
  return <PbrMaterial preset={resolved} color={color} />;
};

const EntityGeometry: React.FC<{ shape: string }> = ({ shape }) => {
  if (shape === "sphere") return <sphereGeometry args={[0.7, 40, 40]} />;
  if (shape === "cylinder") return <cylinderGeometry args={[0.55, 0.55, 1.4, 36]} />;
  if (shape === "cone") return <coneGeometry args={[0.65, 1.5, 32]} />;
  if (shape === "torus") return <torusGeometry args={[0.7, 0.22, 28, 56]} />;
  return <boxGeometry args={[1.1, 1.1, 1.1]} />;
};

export const ComposableWorld3D: React.FC<ComposableWorld3DProps> = ({
  pipeline,
  background,
  entities,
  trajectory = "orbit",
  cutStartSec,
  cutEndSec,
}) => {
  const { width, height } = useVideoConfig();
  const resolvedPipeline: LookdevPipelineKind = pipeline === "pixel_3d" ? "industrial_pbr" : pipeline;
  const meshRefs = useRef<Array<THREE.Mesh | null>>([]);

  return (
    <AbsoluteFill style={{ background: background || "#090e18", overflow: "hidden" }}>
      <LookDevHost
        pipeline={resolvedPipeline}
        background={background}
        width={width}
        height={height}
        camera={{ fov: 36, near: 0.1, far: 140 }}
      >
        <ImperativeWorldController
          entities={entities}
          trajectory={trajectory}
          cutStartSec={cutStartSec}
          cutEndSec={cutEndSec}
          meshRefs={meshRefs}
        />

        <CurlParticleField
          count={260}
          mode={resolvedPipeline === "toon_anime" ? "flow_ribbon" : "vortex"}
          primaryColor={resolvedPipeline === "toon_anime" ? "#f9a8d4" : "#38bdf8"}
          secondaryColor={resolvedPipeline === "toon_anime" ? "#fde047" : "#818cf8"}
          radius={7.5}
          speed={0.45}
          pointSize={22}
        />

        {entities.map((ent, idx) => {
          const p = ent.transform?.pos ?? [idx * 1.6 - (entities.length - 1) * 0.8, 0.85, 0];
          const r = ent.transform?.rot ?? [0, 0, 0];
          const s = ent.transform?.scale ?? [1, 1, 1];
          const props = ent.props ?? {};
          const color = String(props.color || ["#38bdf8", "#f59e0b", "#34d399", "#fb7185", "#818cf8"][idx % 5]);
          const shape = String(props.shape || "box");
          const matPreset = props.material_preset ? String(props.material_preset) : undefined;

          return (
            <mesh
              key={ent.id}
              ref={(el) => {
                meshRefs.current[idx] = el;
              }}
              position={[p[0], p[1], p[2]]}
              rotation={[r[0], r[1], r[2]]}
              scale={[s[0], s[1], s[2]]}
              castShadow
              receiveShadow
            >
              <EntityGeometry shape={shape} />
              <EntityMaterial pipeline={resolvedPipeline} color={color} preset={matPreset} idx={idx} />
            </mesh>
          );
        })}
      </LookDevHost>
    </AbsoluteFill>
  );
};
