import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { AbsoluteFill, interpolate, registerFrameTick, useVideoConfig } from "../../bridge/remotion-shim";
import { LookDevHost, LookdevPipelineKind } from "../core/graphics/LookDevHost";
import { PbrMaterial, PbrMaterialPreset } from "../core/graphics/PbrMaterials";
import { CurlParticleField } from "../core/graphics/CurlParticleField";
import { GltfHeroActor, RoundedBevelBox, TechPedestalActor } from "../core/graphics/CompositeActors3D";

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

const ImperativeWorldController: React.FC<{
  entities: WorldEntitySpec[];
  trajectory: string;
  cutStartSec: number;
  cutEndSec: number;
  groupRefs: React.MutableRefObject<Array<THREE.Group | null>>;
}> = ({ entities, trajectory, cutStartSec, cutEndSec, groupRefs }) => {
  const { camera, scene } = useThree();

  useEffect(() => {
    const updateAt = (timeSec: number) => {
      const span = Math.max(0.1, cutEndSec - cutStartSec);
      const progress = Math.min(1, Math.max(0, (timeSec - cutStartSec) / span));
      const eased = progress < 0.5 ? 2 * progress * progress : 1 - Math.pow(-2 * progress + 2, 2) / 2;

      if (trajectory === "dolly_in") {
        const z = interpolate(eased, [0, 1], [8.8, 5.2], { extrapolateRight: "clamp" });
        camera.position.set(1.2, 2.8, z);
      } else if (trajectory === "pan_canvas") {
        const x = interpolate(eased, [0, 1], [-3.8, 3.8], { extrapolateRight: "clamp" });
        camera.position.set(x, 3.2, 7.6);
      } else {
        const angle = interpolate(progress, [0, 1], [-0.48, 0.58], { extrapolateRight: "clamp" });
        const radius = 6.8;
        camera.position.set(Math.sin(angle) * radius, 2.9, Math.cos(angle) * radius);
      }
      camera.lookAt(0, 1.35, 0);
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld(true);

      for (let idx = 0; idx < entities.length; idx++) {
        const grp = groupRefs.current[idx];
        if (!grp) continue;
        const ent = entities[idx];
        const p = ent.transform?.pos ?? [idx * 1.6 - (entities.length - 1) * 0.8, 0.85, 0];
        const r = ent.transform?.rot ?? [0, 0, 0];
        const anim = String(ent.props?.anim || "bob");

        let dy = 0;
        let dry = 0;
        if (anim === "bob") {
          dy = Math.sin(timeSec * 2.4 + idx * 0.9) * 0.16;
        } else if (anim === "launch") {
          dy = Math.max(0, timeSec - cutStartSec) * 1.15;
        } else if (anim === "spin") {
          dry = timeSec * 0.95;
        } else if (anim === "hero_float") {
          dy = Math.sin(timeSec * 2.0) * 0.12;
          dry = timeSec * 0.55;
        }

        grp.position.set(p[0], p[1] + dy, p[2]);
        grp.rotation.set(r[0], r[1] + dry, r[2]);
      }
      scene.updateMatrixWorld(true);
    };

    updateAt(cutStartSec);
    return registerFrameTick(updateAt);
  }, [camera, scene, entities, trajectory, cutStartSec, cutEndSec, groupRefs]);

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
  const groupRefs = useRef<Array<THREE.Group | null>>([]);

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
          groupRefs={groupRefs}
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
          const shape = String(props.shape || "rounded_box");
          const matPreset = props.material_preset ? String(props.material_preset) : undefined;
          const gltfUrl = props.gltf_url ? String(props.gltf_url) : "";

          return (
            <group
              key={ent.id}
              ref={(el) => {
                groupRefs.current[idx] = el;
              }}
              position={[p[0], p[1], p[2]]}
              rotation={[r[0], r[1], r[2]]}
              scale={[s[0], s[1], s[2]]}
            >
              {gltfUrl ? (
                <GltfHeroActor
                  src={gltfUrl}
                  targetSize={Number(props.target_size) || 2.5}
                  materialOverride={matPreset as PbrMaterialPreset | undefined}
                  overrideColor={props.override_color ? String(props.override_color) : undefined}
                />
              ) : shape === "pedestal" ? (
                <TechPedestalActor accentColor={color} />
              ) : shape === "rounded_box" || shape === "box" ? (
                <RoundedBevelBox>
                  <EntityMaterial pipeline={resolvedPipeline} color={color} preset={matPreset} idx={idx} />
                </RoundedBevelBox>
              ) : (
                <mesh castShadow receiveShadow>
                  {shape === "sphere" ? (
                    <sphereGeometry args={[0.7, 40, 40]} />
                  ) : shape === "cylinder" ? (
                    <cylinderGeometry args={[0.55, 0.55, 1.4, 36]} />
                  ) : shape === "cone" ? (
                    <coneGeometry args={[0.65, 1.5, 32]} />
                  ) : (
                    <torusGeometry args={[0.7, 0.22, 28, 56]} />
                  )}
                  <EntityMaterial pipeline={resolvedPipeline} color={color} preset={matPreset} idx={idx} />
                </mesh>
              )}
            </group>
          );
        })}
      </LookDevHost>
    </AbsoluteFill>
  );
};
