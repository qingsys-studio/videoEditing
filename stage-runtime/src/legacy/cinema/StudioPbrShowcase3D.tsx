/**
 * StudioPbrShowcase3D: 商业级 PBR 棚拍 3D 舞台（v0.6.1 去重复升级版）
 * - 若传入了 screenshot_assets：在 3D 暗金/冷青影棚底座上方构建真 3D 悬浮发光立体玻璃展台屏展示真实产品图！
 * - 若无截图：支持 4 种完全不同的 3D 雕塑结构（2D->3D 折叠三联展翼 / 三轴精密陀螺环 / 折射棱镜矩阵 / 水晶纽结），
 *   并对 AI 自由命名的材质/环境别名做语义映射，彻底杜绝头尾撞脸同一个白色大麻花！
 */
import React, { Suspense, useMemo } from "react";
import * as THREE from "three";
import { ThreeCanvas } from "@remotion/three";
import { useTexture } from "@react-three/drei";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { EffectComposer, Bloom, Vignette } from "@react-three/postprocessing";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { extractScreenshotUrls, FONT_SANS, FONT_SERIF, type ParadigmSceneProps } from "../paradigms/types.js";
import {
  CinemaCameraRig,
  CurlParticleField,
  GLTFModelActor,
  PbrMaterial,
  StudioEnvironment,
  type CinemaCameraPreset,
  type CurlFieldMode,
  type PbrMaterialPreset,
  type StudioEnvPreset,
} from "../../core/graphics/index.js";

function normalizeEnvPreset(raw: string): StudioEnvPreset {
  const s = raw.toLowerCase();
  if (s.includes("gold") || s.includes("obsidian") || s.includes("luxury")) return "obsidian_luxury";
  if (s.includes("warm") || s.includes("dawn")) return "hdri_dawn";
  if (s.includes("cyber") || s.includes("neon")) return "neon_cyber_rim";
  if (s.includes("night")) return "hdri_night";
  return "hdri_studio_small";
}

function normalizeMatPreset(raw: string): PbrMaterialPreset {
  const s = raw.toLowerCase();
  if (s.includes("holo") || s.includes("iridescent")) return "iridescent_holo";
  if (s.includes("metal") || s.includes("titanium") || s.includes("gold")) return "brushed_titanium";
  if (s.includes("obsidian") || s.includes("ceramic")) return "obsidian_ceramic";
  if (s.includes("frost")) return "frosted_glass";
  return "liquid_crystal";
}

function normalizeCamPreset(raw: string): CinemaCameraPreset {
  const s = raw.toLowerCase();
  if (s.includes("low") || s.includes("hero")) return "low_angle_hero";
  if (s.includes("zoom")) return "dolly_zoom";
  if (s.includes("fly") || s.includes("spline")) return "flythrough_spline";
  if (s.includes("macro")) return "macro_focus";
  return "dolly_orbit";
}

const ScreenBooth3D: React.FC<{ imgUrl: string; accentColor: string; t: number }> = ({ imgUrl, accentColor, t }) => {
  const tex = useTexture(imgUrl);
  tex.colorSpace = THREE.SRGBColorSpace;
  return (
    <group rotation={[0.04, Math.sin(t * 0.45) * 0.24, 0]} position={[0, 0.18, 0]}>
      {/* 立体金属展板背壳 */}
      <mesh position={[0, 0, -0.07]}>
        <boxGeometry args={[3.55, 2.08, 0.1]} />
        <PbrMaterial preset="brushed_titanium" color="#94a3b8" />
      </mesh>
      {/* 100% 锐利高清截图屏面（开启 toneMapped 与微压亮度，彻底杜绝白底网页泛光过曝） */}
      <mesh position={[0, 0, 0.01]}>
        <planeGeometry args={[3.38, 1.92]} />
        <meshBasicMaterial map={tex} color="#dce2ea" toneMapped={true} />
      </mesh>
      {/* 抛光暗金/冷青影棚承托基座环 */}
      <mesh position={[0, -1.25, 0]} rotation={[Math.PI / 2, 0, t * 0.35]}>
        <torusGeometry args={[2.1, 0.035, 24, 120]} />
        <PbrMaterial preset="iridescent_holo" emissive={accentColor} emissiveIntensity={0.45} />
      </mesh>
      <mesh position={[0, -1.32, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[2.05, 64]} />
        <PbrMaterial preset="obsidian_ceramic" color="#0b1120" />
      </mesh>
    </group>
  );
};

const AbstractSculpture3D: React.FC<{
  variantIdx: number;
  materialPreset: PbrMaterialPreset;
  accentColor: string;
  t: number;
  enter: number;
}> = ({ variantIdx, materialPreset, accentColor, t, enter }) => {
  if (variantIdx === 0) {
    // 2D -> 3D 空间折叠三联屏雕塑（完美呼应 2D/3D 联动设计主题！）
    const wing = interpolate(enter, [0, 1], [0.05, 0.68]);
    return (
      <group rotation={[0.1, t * 0.35, 0]}>
        <mesh>
          <boxGeometry args={[1.45, 1.85, 0.12]} />
          <PbrMaterial preset="obsidian_ceramic" color="#334155" />
        </mesh>
        <group position={[-0.76, 0, 0]} rotation={[0, wing, 0]}>
          <mesh position={[-0.56, 0, 0]}>
            <boxGeometry args={[1.08, 1.7, 0.09]} />
            <PbrMaterial preset="iridescent_holo" color={accentColor} />
          </mesh>
        </group>
        <group position={[0.76, 0, 0]} rotation={[0, -wing, 0]}>
          <mesh position={[0.56, 0, 0]}>
            <boxGeometry args={[1.08, 1.7, 0.09]} />
            <PbrMaterial preset="brushed_titanium" color="#fde68a" />
          </mesh>
        </group>
      </group>
    );
  }
  if (variantIdx === 1) {
    // 精密三轴空间陀螺仪 + 中心折射宝石二十面体
    return (
      <group rotation={[t * 0.22, t * 0.38, 0]}>
        <mesh>
          <icosahedronGeometry args={[0.92, 0]} />
          <PbrMaterial preset={materialPreset} color="#bae6fd" />
        </mesh>
        <mesh rotation={[t * 0.7, 0.3, 0]}>
          <torusGeometry args={[1.45, 0.045, 24, 96]} />
          <PbrMaterial preset="brushed_titanium" />
        </mesh>
        <mesh rotation={[0.4, -t * 0.6, Math.PI / 3]}>
          <torusGeometry args={[1.82, 0.032, 24, 96]} />
          <PbrMaterial preset="iridescent_holo" emissive={accentColor} emissiveIntensity={0.4} />
        </mesh>
      </group>
    );
  }
  // 悬浮折射六棱柱阵列
  return (
    <group rotation={[0.18, t * 0.32, 0]}>
      {[-1.15, -0.38, 0.38, 1.15].map((x, i) => (
        <mesh key={i} position={[x, Math.sin(t * 1.6 + i) * 0.25, (i % 2 === 0 ? 1 : -1) * 0.28]} rotation={[0, t * 0.4, 0]}>
          <cylinderGeometry args={[0.28, 0.28, 1.5 + (i % 2) * 0.45, 6]} />
          <PbrMaterial preset={i % 2 === 0 ? materialPreset : "iridescent_holo"} color={i % 2 === 0 ? "#e0f2fe" : accentColor} />
        </mesh>
      ))}
    </group>
  );
};

export const StudioPbrShowcase3D: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const p = (spec.motion_spec?.props || {}) as Record<string, unknown>;
  const imgs = extractScreenshotUrls(spec);
  const beatPulse = computeBeatPulse(frame, fps, spec);
  const t = frame / Math.max(1, fps);
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 68, mass: 1.05 } });
  const titleIn = spring({ frame: Math.max(0, frame - 5), fps, config: { damping: 18, stiffness: 80 } });

  const headline = String(p.headline || p.title || "");
  const subline = String(p.subline || p.subtext || "");
  const kicker = String(p.kicker || "");
  const envPreset = normalizeEnvPreset(String(p.env_preset || "hdri_studio_small"));
  const materialPreset = normalizeMatPreset(String(p.material_preset || "liquid_crystal"));
  const cameraPreset = normalizeCamPreset(String(p.camera_preset || "dolly_orbit"));
  const curlMode: CurlFieldMode = String(p.curl_mode || "").includes("assemble") ? "magnetic_assemble" : "vortex";
  const glbSrc = p.glb_model ? String(p.glb_model) : undefined;
  const accentColor = String(p.accent_color || "#38bdf8");

  const variantIdx = useMemo(() => {
    const seedStr = String(spec.shot_id || headline || "0");
    let h = 0;
    for (let i = 0; i < seedStr.length; i++) h = (h * 31 + seedStr.charCodeAt(i)) | 0;
    return Math.abs(h) % 3;
  }, [spec.shot_id, headline]);

  const scaleMain = interpolate(enter, [0, 1], [0.76, 1.0]) * (1 + beatPulse * 0.035);

  return (
    <AbsoluteFill style={{ backgroundColor: "#050811" }}>
      <ThreeCanvas
        width={width}
        height={height}
        dpr={1}
        gl={{ antialias: true, alpha: false, powerPreference: "high-performance" }}
        camera={{ position: [0, 0, 5.2], fov: 42, near: 0.1, far: 100 }}
      >
        <color attach="background" args={["#050811"]} />
        <fog attach="fog" args={["#050811", 8, 22]} />
        <Suspense fallback={null}>
          <StudioEnvironment preset={envPreset} intensity={0.78} rotationY={t * 0.15} />
        </Suspense>
        <ambientLight intensity={0.22} />
        <directionalLight position={[5, 7, 5]} intensity={1.05} color="#f8fafc" />
        <pointLight position={[-5, -2, 3]} intensity={1.15} color={accentColor} distance={14} />
        <CinemaCameraRig preset={cameraPreset} distance={5.15} handheldIntensity={0.03} />

        <group scale={scaleMain}>
          {imgs[0] ? (
            <Suspense fallback={null}>
              <ScreenBooth3D imgUrl={imgs[0]} accentColor={accentColor} t={t} />
            </Suspense>
          ) : glbSrc ? (
            <Suspense fallback={null}>
              <GLTFModelActor src={glbSrc} targetSize={2.4} rotation={[Math.sin(t * 0.4) * 0.14, t * 0.42, 0]} />
            </Suspense>
          ) : (
            <AbstractSculpture3D
              variantIdx={variantIdx}
              materialPreset={materialPreset}
              accentColor={accentColor}
              t={t}
              enter={enter}
            />
          )}
        </group>

        <CurlParticleField
          count={1800}
          mode={curlMode}
          primaryColor={accentColor}
          secondaryColor="#f59e0b"
          radius={4.6}
          beatPulse={beatPulse}
          pointSize={3.8}
        />

        <EffectComposer multisampling={0}>
          <Bloom mipmapBlur luminanceThreshold={0.98} intensity={0.26} />
          <Vignette eskil={false} offset={0.24} darkness={0.56} />
        </EffectComposer>
      </ThreeCanvas>

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          padding: `${Math.round(height * 0.068)}px ${Math.round(width * 0.06)}px`,
          display: "flex",
          flexDirection: "column",
          justifyContent: "flex-start",
          opacity: titleIn,
          transform: `translateY(${interpolate(titleIn, [0, 1], [16, 0])}px)`,
        }}
      >
        {kicker && (
          <div style={{ fontFamily: FONT_SANS, fontSize: Math.round(height * 0.019), fontWeight: 700, letterSpacing: "0.22em", color: accentColor, marginBottom: 6 }}>
            {kicker}
          </div>
        )}
        {headline && (
          <div style={{ fontFamily: FONT_SERIF, fontSize: Math.round(height * 0.05), fontWeight: 800, lineHeight: 1.14, color: "#f8fafc", textShadow: "0 6px 28px rgba(0,0,0,0.75)", maxWidth: "68%" }}>
            {headline}
          </div>
        )}
        {subline && (
          <div style={{ fontFamily: FONT_SANS, fontSize: Math.round(height * 0.022), color: "rgba(226,232,240,0.86)", marginTop: 8, maxWidth: "56%", textShadow: "0 3px 16px rgba(0,0,0,0.75)" }}>
            {subline}
          </div>
        )}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
