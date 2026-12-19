import React, { useEffect } from "react";
import { useThree } from "@react-three/fiber";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "../../bridge/remotion-shim";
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

const WorldCameraRig: React.FC<{
  timeSec: number;
  cutStartSec: number;
  cutEndSec: number;
  trajectory: string;
}> = ({ timeSec, cutStartSec, cutEndSec, trajectory }) => {
  const { camera } = useThree();
  const span = Math.max(0.1, cutEndSec - cutStartSec);
  const progress = Math.min(1, Math.max(0, (timeSec - cutStartSec) / span));

  useEffect(() => {
    if (trajectory === "dolly_in") {
      const z = interpolate(progress, [0, 1], [11.2, 6.2], { extrapolateRight: "clamp" });
      camera.position.set(1.8, 3.6, z);
    } else if (trajectory === "pan_canvas") {
      const x = interpolate(progress, [0, 1], [-4.2, 4.2], { extrapolateRight: "clamp" });
      camera.position.set(x, 4.0, 8.6);
    } else {
      const angle = interpolate(progress, [0, 1], [-0.52, 0.52], { extrapolateRight: "clamp" });
      const radius = 8.4;
      camera.position.set(Math.sin(angle) * radius, 3.9, Math.cos(angle) * radius);
    }
    camera.lookAt(0, 1.1, 0);
    camera.updateProjectionMatrix();
  }, [camera, progress, trajectory]);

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
        roughness={0.28}
        metalness={0.05}
        clearcoat={0.85}
        clearcoatRoughness={0.18}
        envMapIntensity={1.25}
      />
    );
  }
  const pbrPool: PbrMaterialPreset[] = ["brushed_titanium", "obsidian_ceramic", "iridescent_holo", "frosted_glass"];
  const resolved = (preset as PbrMaterialPreset) || pbrPool[idx % pbrPool.length];
  return <PbrMaterial preset={resolved} color={color} />;
};

const EntityGeometry: React.FC<{ shape: string }> = ({ shape }) => {
  if (shape === "sphere") return <sphereGeometry args={[0.7, 36, 36]} />;
  if (shape === "cylinder") return <cylinderGeometry args={[0.55, 0.55, 1.4, 32]} />;
  if (shape === "cone") return <coneGeometry args={[0.65, 1.5, 28]} />;
  if (shape === "torus") return <torusGeometry args={[0.7, 0.22, 24, 48]} />;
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
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const smoothTimeSec = frame / Math.max(1, fps);
  const resolvedPipeline: LookdevPipelineKind = pipeline === "pixel_3d" ? "industrial_pbr" : pipeline;

  return (
    <AbsoluteFill style={{ background: background || "#090e18", overflow: "hidden" }}>
      <LookDevHost
        pipeline={resolvedPipeline}
        background={background}
        width={width}
        height={height}
        camera={{ fov: 36, near: 0.1, far: 140 }}
      >
        <WorldCameraRig
          timeSec={smoothTimeSec}
          cutStartSec={cutStartSec}
          cutEndSec={cutEndSec}
          trajectory={trajectory}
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
          const anim = String(props.anim || "bob");
          const matPreset = props.material_preset ? String(props.material_preset) : undefined;

          let dy = 0;
          let dry = 0;
          if (anim === "bob") {
            dy = Math.sin(smoothTimeSec * 2.6 + idx * 0.9) * 0.22;
          } else if (anim === "launch") {
            dy = Math.max(0, smoothTimeSec - cutStartSec) * 1.25;
          } else if (anim === "spin") {
            dry = smoothTimeSec * 1.2;
          }

          return (
            <mesh
              key={ent.id}
              position={[p[0], p[1] + dy, p[2]]}
              rotation={[r[0], r[1] + dry, r[2]]}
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
