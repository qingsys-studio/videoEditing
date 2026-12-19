/**
 * 真 WebGL Three.js + HDR Postprocessing 合成舞台（Scene3DStage）。
 * - 运行在 @remotion/three 的 <ThreeCanvas> 与 <EffectComposer> 之下
 * - 完整支持 6 大领域 FX Style Library 光影色调、物理弹簧阻尼、背景几何体与粒子形态
 * - 兼顾 16:9 横屏与 9:16 竖屏视觉安全区（y: 10% ~ 76%），彻底避让底部字幕区（y: 78% ~ 94%）
 */

import React from "react";
import * as THREE from "three";
import { useThree } from "@react-three/fiber";
import { EffectComposer, Bloom, ChromaticAberration, Noise, Vignette } from "@react-three/postprocessing";
import { BlendFunction } from "postprocessing";
import { ThreeCanvas } from "@remotion/three";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { FxPresetConfig, ShotSpecInput } from "../types.js";
import { TerrainRadarMesh } from "./TerrainRadarMesh.js";
import { TrajectoryArc3D } from "./TrajectoryArc3D.js";
import { ParticleVortex3D } from "./ParticleVortex3D.js";
import { SpatialScreen3D } from "./SpatialScreen3D.js";
import { MultiScreenCascade3D } from "./MultiScreenCascade3D.js";
import { SpatialTypography3D } from "./SpatialTypography3D.js";
import { FxDomainBackdrop3D } from "./FxDomainBackdrop3D.js";

interface ThemePalette {
  bg: string;
  accent: string;
  secondary: string;
  text: string;
  subtext: string;
  backdrop: string;
}

const THEME_PALETTES: Record<string, ThemePalette> = {
  obsidian_neon_dark: {
    bg: "#1A263C",
    accent: "#38BDF8",
    secondary: "#818CF8",
    text: "#F8FAFC",
    subtext: "#CBD5E1",
    backdrop: "rgba(7, 12, 26, 0.76)",
  },
  amber_tension: {
    bg: "#2E211D",
    accent: "#F59E0B",
    secondary: "#EF4444",
    text: "#FFFBEB",
    subtext: "#FDE68A",
    backdrop: "rgba(28, 16, 12, 0.78)",
  },
  emerald_telemetry: {
    bg: "#18302D",
    accent: "#10B981",
    secondary: "#22D3EE",
    text: "#ECFDF5",
    subtext: "#A7F3D0",
    backdrop: "rgba(9, 26, 24, 0.78)",
  },
  solar_gold_climax: {
    bg: "#322A1E",
    accent: "#FBBF24",
    secondary: "#F97316",
    text: "#FFFBEB",
    subtext: "#FDE68A",
    backdrop: "rgba(28, 22, 12, 0.78)",
  },
  "tech-cyber-telemetry": {
    bg: "#1A263C",
    accent: "#38BDF8",
    secondary: "#818CF8",
    text: "#F8FAFC",
    subtext: "#CBD5E1",
    backdrop: "rgba(7, 12, 26, 0.76)",
  },
  "industrial-precision-cad": {
    bg: "#1B283A",
    accent: "#60A5FA",
    secondary: "#94A3B8",
    text: "#F1F5F9",
    subtext: "#CBD5E1",
    backdrop: "rgba(10, 18, 32, 0.78)",
  },
  "lifestyle-editorial-warm": {
    bg: "#F4EFE6",
    accent: "#C26D3A",
    secondary: "#D99B52",
    text: "#1F2421",
    subtext: "#4B5563",
    backdrop: "rgba(244, 239, 230, 0.86)",
  },
  "kids-playful-papercraft": {
    bg: "#FFF6E5",
    accent: "#FF5E5B",
    secondary: "#00CECB",
    text: "#1E293B",
    subtext: "#475569",
    backdrop: "rgba(255, 246, 229, 0.86)",
  },
  "anime-cel-kinetic": {
    bg: "#21193A",
    accent: "#F43F5E",
    secondary: "#22D3EE",
    text: "#FFFFFF",
    subtext: "#E2E8F0",
    backdrop: "rgba(20, 12, 42, 0.78)",
  },
  "game-hud-voxel-arcade": {
    bg: "#1B2138",
    accent: "#A3E635",
    secondary: "#C084FC",
    text: "#F8FAFC",
    subtext: "#CBD5E1",
    backdrop: "rgba(14, 18, 34, 0.78)",
  },
};

function resolveThemePalette(
  themeKey: string,
  fxPreset?: FxPresetConfig,
  overrideAccent?: string
): ThemePalette {
  const key = themeKey.toLowerCase().trim();
  const explicitPalette = THEME_PALETTES[key];
  const presetPal = fxPreset?.palette;
  const fallback = THEME_PALETTES.obsidian_neon_dark;

  // 若显式指定了分幕变奏主题（如 amber_tension / emerald_telemetry / solar_gold_climax），优先使用分幕色板；
  // 否则优先使用 fx_preset 色板
  const isActVariant =
    key === "amber_tension" || key === "emerald_telemetry" || key === "solar_gold_climax";
  const base: ThemePalette = isActVariant
    ? explicitPalette
    : presetPal
      ? {
          bg: presetPal.bg || explicitPalette?.bg || fallback.bg,
          accent: presetPal.accent || explicitPalette?.accent || fallback.accent,
          secondary: presetPal.secondary || explicitPalette?.secondary || fallback.secondary,
          text: presetPal.text || explicitPalette?.text || fallback.text,
          subtext: presetPal.subtext || explicitPalette?.subtext || fallback.subtext,
          backdrop: presetPal.backdrop || explicitPalette?.backdrop || fallback.backdrop,
        }
      : explicitPalette || fallback;

  return {
    ...base,
    accent: overrideAccent && overrideAccent.trim() ? overrideAccent.trim() : base.accent,
  };
}

interface CinematicCamera3DProps {
  rig: string;
  focusX: number;
  focusY: number;
  isLandscape: boolean;
  springConfig: { damping: number; stiffness: number; mass: number };
}

const CinematicCamera3D: React.FC<CinematicCamera3DProps> = ({
  rig,
  focusX,
  focusY,
  isLandscape,
  springConfig,
}) => {
  const { camera } = useThree();
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = frame / Math.max(1, fps);
  const progress = frame / Math.max(1, durationInFrames - 1);

  const sp = spring({
    frame,
    fps,
    config: springConfig,
  });

  // 横屏模式下视野更宽，相机略微拉近以保持 3D 屏幕主体大气饱满
  const zFactor = isLandscape ? 0.84 : 1.0;
  const normRig = rig.toLowerCase();
  let camPos: [number, number, number] = [0, 1.4, 7.2 * zFactor];
  let lookAt: [number, number, number] = [0, 0.25, 0];

  if (normRig === "orbit_reveal") {
    const angle = interpolate(sp, [0, 1], [-0.88, 0.16]) + progress * 0.34;
    const radius = (interpolate(sp, [0, 1], [8.5, 6.0]) - progress * 0.65) * zFactor;
    const y = interpolate(sp, [0, 1], [3.3, 0.95]) - progress * 0.35;
    camPos = [Math.sin(angle) * radius, y, Math.cos(angle) * radius];
    lookAt = [0, 0.25, 0];
  } else if (normRig === "macro_cursor_focus") {
    const tx = (focusX - 0.5) * (isLandscape ? 5.2 : 4.2);
    const ty = (0.5 - focusY) * (isLandscape ? 2.8 : 2.5) + 0.35;
    const push = spring({
      frame: Math.max(0, frame - 6),
      fps,
      config: springConfig,
    });
    camPos = [
      interpolate(push, [0, 1], [-2.4, tx + 0.3]) + Math.sin(t * 1.4) * 0.14,
      interpolate(push, [0, 1], [1.8, ty + 0.16]) + Math.cos(t * 1.2) * 0.09,
      (interpolate(push, [0, 1], [7.2, 3.6]) - progress * 0.4) * zFactor,
    ];
    lookAt = [interpolate(push, [0, 1], [0, tx]), interpolate(push, [0, 1], [0.25, ty]), 0];
  } else if (normRig === "whip_pan") {
    const whip = spring({
      frame,
      fps,
      config: {
        damping: Math.max(10, springConfig.damping - 2),
        stiffness: springConfig.stiffness + 35,
        mass: Math.max(0.65, springConfig.mass - 0.1),
      },
    });
    camPos = [
      interpolate(whip, [0, 1], [7.2, -0.35]) - progress * 1.0,
      interpolate(whip, [0, 1], [2.2, 0.72]),
      (interpolate(whip, [0, 1], [8.0, 5.6]) - progress * 0.6) * zFactor,
    ];
    lookAt = [interpolate(whip, [0, 1], [1.8, 0]), 0.25, 0];
  } else if (normRig === "match_cut") {
    camPos = [
      Math.sin(t * 0.8) * 1.05,
      Math.cos(t * 0.7) * 0.55 + 0.2,
      (interpolate(sp, [0, 1], [3.4, 6.6]) + progress * 0.85) * zFactor,
    ];
    lookAt = [0, 0.2, 0];
  } else {
    camPos = [
      Math.sin(t * 0.9) * 1.1,
      interpolate(sp, [0, 1], [3.9, 1.75]) - progress * 0.55,
      (interpolate(sp, [0, 1], [9.2, 5.9]) - progress * 1.1) * zFactor,
    ];
    lookAt = [0, -0.15 + progress * 0.35, -1.2];
  }

  camera.position.set(camPos[0], camPos[1], camPos[2]);
  camera.lookAt(lookAt[0], lookAt[1], lookAt[2]);
  return null;
};

export interface Scene3DStageProps {
  spec: ShotSpecInput;
  customScene3D?: React.ReactNode;
}

export const Scene3DStage: React.FC<Scene3DStageProps> = ({ spec, customScene3D }) => {
  const { width, height } = useVideoConfig();
  const isLandscape = width > height;
  const ms = spec.motion_spec || {};
  const props = ms.props || {};
  const fxPreset = spec.fx_preset;
  const themeKey = String(
    props.color_theme || ms.lookdev_preset || ms.fx_style || spec.fx_style || "obsidian_neon_dark"
  );
  const palette = resolveThemePalette(
    themeKey,
    fxPreset,
    typeof props.accent_color === "string" ? props.accent_color : undefined
  );
  const accent = palette.accent;
  const secondary = palette.secondary;
  const bgHex = palette.bg;

  const springConfig = {
    damping: Number(fxPreset?.physics?.damping ?? 16),
    stiffness: Number(fxPreset?.physics?.stiffness ?? 95),
    mass: Number(fxPreset?.physics?.mass ?? 1.0),
  };

  const bgGeometry = String(fxPreset?.scene?.bg_geometry || "terrain_radar").toLowerCase();
  const bloomIntensity = Number(fxPreset?.scene?.bloom_intensity ?? 1.3);
  const bloomThreshold = Number(fxPreset?.scene?.bloom_threshold ?? 0.78);
  const chromaticVal = Number(fxPreset?.scene?.chromatic_offset ?? 0.0012);
  const noiseOpacity = Number(fxPreset?.scene?.noise_opacity ?? 0.045);
  const vignetteDarkness = Number(fxPreset?.scene?.vignette_darkness ?? 0.22);

  const container = String(ms.stage_container || "particle_metaphor").toLowerCase();
  const rig = String(ms.camera_rig || "spring_dolly_in");
  const headline = String(props.headline || props.title || "");
  const subtext = String(props.subtext || ms.visual_metaphor || "");
  const hudCode = String(props.badge || `SHOT // ${spec.shot_id} · ${container.toUpperCase()}`);
  const imgUrl = props.screenshot_data_url;
  const imgUrls = Array.isArray(props.screenshot_data_urls)
    ? props.screenshot_data_urls
    : imgUrl
      ? [imgUrl]
      : [];
  const focusX = typeof props.focus_x === "number" ? props.focus_x : 0.52;
  const focusY = typeof props.focus_y === "number" ? props.focus_y : 0.48;
  const metricValue = typeof props.metric_value === "number" ? props.metric_value : undefined;
  const metricSuffix = String(props.metric_suffix || "");
  const metricLabel = String(props.metric_label || "");
  const reserveSubtitleZone = spec.reserve_subtitle_zone !== false;

  const chromaticOffset = React.useMemo(
    () => new THREE.Vector2(chromaticVal, chromaticVal * 0.7),
    [chromaticVal]
  );

  // 根据 6 大领域 FX 风格动态渲染背景几何体
  const renderDomainBackdrop = (yOffset = -3.1) => {
    if (bgGeometry !== "terrain_radar") {
      return (
        <FxDomainBackdrop3D
          geometryKind={bgGeometry}
          accentColor={accent}
          secondaryColor={secondary}
        />
      );
    }
    return (
      <TerrainRadarMesh
        accentColor={accent}
        secondaryColor={secondary}
        elevationScale={1.45}
        position={[0, yOffset, -2.2]}
      />
    );
  };

  // 横屏 16:9 放大 3D 屏幕比例并略微上移，给底部字幕安全区留出洁净视觉空间
  const screenW = isLandscape ? 6.1 : 4.8;
  const screenH = isLandscape ? 3.45 : 2.85;
  const screenY = reserveSubtitleZone ? 0.52 : 0.25;

  const renderPreset3D = () => {
    if (container === "multi_screen_cascade" || imgUrls.length >= 2) {
      return (
        <>
          {renderDomainBackdrop(-3.2)}
          <group position={[0, reserveSubtitleZone ? 0.35 : 0, 0]} scale={isLandscape ? 1.15 : 1.0}>
            <MultiScreenCascade3D imageDataUrls={imgUrls} accentColor={accent} />
          </group>
          <ParticleVortex3D count={850} mode="flow_field" accentColor={accent} secondaryColor={secondary} />
        </>
      );
    }
    if (container === "terrain_radar" || container === "particle_metaphor") {
      return (
        <>
          {bgGeometry === "terrain_radar" ? (
            <TerrainRadarMesh accentColor={accent} secondaryColor={secondary} elevationScale={2.3} />
          ) : (
            renderDomainBackdrop(-2.4)
          )}
          <ParticleVortex3D
            count={Number(fxPreset?.scene?.particle_count ?? 1500)}
            mode="vortex"
            accentColor={accent}
            secondaryColor={secondary}
          />
        </>
      );
    }
    if (container === "trajectory_arc") {
      return (
        <>
          {renderDomainBackdrop(-2.6)}
          <TrajectoryArc3D accentColor={accent} secondaryColor={secondary} />
          <ParticleVortex3D count={900} mode="flow_field" accentColor={accent} secondaryColor={secondary} />
        </>
      );
    }
    if (
      container === "glass_browser_3d" ||
      container === "device_mockup_float" ||
      container === "macro_magnifier" ||
      container === "spatial_screen"
    ) {
      const isMacro = container === "macro_magnifier" || rig.toLowerCase() === "macro_cursor_focus";
      return (
        <>
          {renderDomainBackdrop(-3.2)}
          <TrajectoryArc3D accentColor={accent} secondaryColor={secondary} />
          <SpatialScreen3D
            imageDataUrl={imgUrl}
            accentColor={accent}
            width3d={screenW}
            height3d={screenH}
            focusX={focusX}
            focusY={focusY}
            showTelemetryLead={isMacro || true}
            position={[0, screenY, 0]}
            rotation={[0.03, isMacro ? -0.12 : -0.07, 0]}
          />
          <ParticleVortex3D count={750} mode="flow_field" accentColor={accent} secondaryColor={secondary} />
        </>
      );
    }
    // kinetic_headline / outro
    return (
      <>
        {bgGeometry !== "terrain_radar" ? renderDomainBackdrop(-2.6) : null}
        <ParticleVortex3D count={1800} mode="morph_torus" accentColor={accent} secondaryColor={secondary} />
        <TrajectoryArc3D accentColor={accent} secondaryColor={secondary} />
      </>
    );
  };

  const typoLayout =
    container === "kinetic_headline"
      ? "center_hero"
      : container === "trajectory_arc"
        ? "top_hud"
        : "bottom_editorial";

  return (
    <div style={{ width: "100%", height: "100%", position: "relative", overflow: "hidden", background: bgHex }}>
      <ThreeCanvas
        width={width}
        height={height}
        camera={{ fov: isLandscape ? 42 : 46, near: 0.1, far: 100, position: [0, 1.5, 7.5] }}
        gl={{ antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: true }}
      >
        <color attach="background" args={[bgHex]} />
        <fog attach="fog" args={[bgHex, 9, 24]} />
        <ambientLight intensity={0.72} />
        <pointLight position={[6, 8, 6]} intensity={2.2} color={accent} />
        <pointLight position={[-6, -4, 4]} intensity={1.4} color={secondary} />

        <CinematicCamera3D
          rig={rig}
          focusX={focusX}
          focusY={focusY}
          isLandscape={isLandscape}
          springConfig={springConfig}
        />
        {customScene3D ?? renderPreset3D()}

        <EffectComposer multisampling={0}>
          <Bloom mipmapBlur luminanceThreshold={bloomThreshold} intensity={bloomIntensity} radius={0.62} />
          <ChromaticAberration
            blendFunction={BlendFunction.NORMAL}
            offset={chromaticOffset}
            radialModulation={false}
            modulationOffset={0.15}
          />
          <Noise opacity={noiseOpacity} />
          <Vignette eskil={false} offset={0.32} darkness={vignetteDarkness} />
        </EffectComposer>
      </ThreeCanvas>

      {/* 纯视觉空间大字与 HUD 遥测标尺层（严格收敛在视觉安全区 y: 10% ~ 76%） */}
      <SpatialTypography3D
        headline={headline}
        subtext={subtext}
        hudCode={hudCode}
        accentColor={accent}
        secondaryColor={secondary}
        textColor={palette.text}
        subtextColor={palette.subtext}
        backdropColor={palette.backdrop}
        metricValue={metricValue}
        metricSuffix={metricSuffix}
        metricLabel={metricLabel}
        layout={typoLayout}
        springConfig={springConfig}
        reserveSubtitleZone={reserveSubtitleZone}
      />
    </div>
  );
};
