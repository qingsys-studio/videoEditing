/**
 * RuntimeResolver（单一真相运行时注册表）：
 * 1. 收口全部 27 种经典画面积木及其历史/新契约别名映射（修复 voxel_builder_3d 等别名失配）；
 * 2. 禁止静默回退到错误主题舞台（未知 ID 输出结构化告警并走中性安全卡片降级）；
 * 3. 提供多皮肤字幕样式预设，全量对接 SubtitleOverlay2D。
 */

import React from "react";
import { AbsoluteFill } from "../../bridge/remotion-shim";
import { PARADIGM_2D_REGISTRY } from "../legacy/paradigms/registry";
import type { ParadigmSceneProps } from "../legacy/paradigms/types";

const STAGE_ALIAS_MAP: Record<string, string> = {
  // 3D 程序化体素 & 地球
  voxel_builder_3d: "voxel_scene_builder_3d",
  proceduralvoxelbuilder3d: "voxel_scene_builder_3d",
  voxel_cat_desk: "voxel_scene_builder_3d",
  greatcircleglobe3d: "great_circle_globe_3d",
  globe_3d: "great_circle_globe_3d",
  // 高清 2D & 图解 & 杂志
  roirevealstage2d: "roi_reveal_2d",
  editorialpapercanvas2d: "editorial_paper_canvas",
  diagramcanvas2d: "diagram_canvas",
  collageboard2d: "collage_board",
  comicpanel2d: "comic_panel",
  crispuishowcase2d: "crisp_ui_showcase",
  kinetictypestage2d: "kinetic_type",
  kinetic_headline: "kinetic_type",
  datametricstory2d: "data_story",
  laserprismstage2d: "laser_prism",
  zeninkstage2d: "zen_ink",
  uipopout25d: "ui_popout_25d",
  voxelshowcase2d: "voxel_stage",
  // 电影感 3D 造景
  studiopbrshowcase3d: "studio_pbr_showcase",
  cinemacorridor3d: "cinema_corridor_3d",
  voxelworld3d: "voxel_world_3d",
  blackholecinemastage: "blackhole_cinema",
  rainglassbokehstage: "rain_glass_bokeh",
  snowgodrays3d: "snow_godrays_3d",
  auroraflarestage: "aurora_flare_cinema",
  infinitecanvasstage: "infinite_canvas",
  splitscanstage: "split_scan_ar",
};

export interface StageResolutionResult {
  component: React.FC<ParadigmSceneProps>;
  canonicalId: string;
  matched: boolean;
  warning?: string;
}

const NeutralUnknownStageFallback: React.FC<ParadigmSceneProps & { requestedId: string }> = ({
  spec,
  requestedId,
}) => (
  <AbsoluteFill
    style={{
      background: "#111827",
      color: "#f8fafc",
      justifyContent: "center",
      alignItems: "center",
      padding: 64,
      boxSizing: "border-box",
    }}
  >
    <div
      style={{
        border: "1px solid rgba(251, 191, 36, 0.45)",
        background: "rgba(30, 41, 59, 0.85)",
        borderRadius: 16,
        padding: "28px 40px",
        textAlign: "center",
      }}
    >
      <div style={{ fontSize: 16, color: "#fbbf24", fontWeight: 700, letterSpacing: 1.5 }}>
        RUNTIME RESOLVER · STAGE FALLBACK
      </div>
      <div style={{ fontSize: 34, fontWeight: 800, marginTop: 10 }}>
        {spec.headline || `未注册舞台标识: ${requestedId}`}
      </div>
    </div>
  </AbsoluteFill>
);

export function normalizeStageId(raw?: string): string {
  const clean = String(raw || "").trim().toLowerCase();
  if (!clean) return "";
  return STAGE_ALIAS_MAP[clean] || clean;
}

export function resolveStageComponent(rawStageId?: string): StageResolutionResult {
  const canonicalId = normalizeStageId(rawStageId);
  const direct = PARADIGM_2D_REGISTRY[canonicalId];
  if (direct) {
    return { component: direct, canonicalId, matched: true };
  }
  const warning = `[RuntimeResolver][UNKNOWN_STAGE] 未找到舞台 '${rawStageId}'（规范化: '${canonicalId}'），拒绝回退到无关主题，已切入中性降级卡片`;
  console.warn(warning);
  return {
    component: (props) => <NeutralUnknownStageFallback {...props} requestedId={String(rawStageId || "")} />,
    canonicalId: "unknown_neutral_fallback",
    matched: false,
    warning,
  };
}

export interface SubtitleSkinSpec {
  font_family: string;
  font_size: number;
  font_weight: number;
  text_color: string;
  accent_color: string;
  stroke_color: string;
  stroke_width: number;
  bg_color: string;
  border_radius: number;
  position: string;
  effect: string;
}

const SUBTITLE_SKIN_PRESETS: Record<string, SubtitleSkinSpec> = {
  anime_pop: {
    font_family: "sans",
    font_size: 46,
    font_weight: 800,
    text_color: "#4a1d3f",
    accent_color: "#ec4899",
    stroke_color: "#ffffff",
    stroke_width: 3,
    bg_color: "rgba(255, 241, 246, 0.94)",
    border_radius: 999,
    position: "bottom",
    effect: "spring_pop",
  },
  neon_glow: {
    font_family: "sans",
    font_size: 44,
    font_weight: 700,
    text_color: "#f0f9ff",
    accent_color: "#38bdf8",
    stroke_color: "#0c4a6e",
    stroke_width: 2,
    bg_color: "rgba(7, 15, 32, 0.84)",
    border_radius: 14,
    position: "bottom",
    effect: "fade_slide",
  },
  editorial_bar: {
    font_family: "serif",
    font_size: 42,
    font_weight: 700,
    text_color: "#1e293b",
    accent_color: "#f59e0b",
    stroke_color: "transparent",
    stroke_width: 0,
    bg_color: "rgba(255, 251, 235, 0.92)",
    border_radius: 10,
    position: "bottom",
    effect: "fade_slide",
  },
  glass_pill: {
    font_family: "sans",
    font_size: 44,
    font_weight: 700,
    text_color: "#ffffff",
    accent_color: "#38bdf8",
    stroke_color: "rgba(0,0,0,0.65)",
    stroke_width: 1,
    bg_color: "rgba(11, 15, 23, 0.82)",
    border_radius: 999,
    position: "bottom",
    effect: "spring_pop",
  },
};

export function resolveSubtitleSkinSpec(styleId?: string): SubtitleSkinSpec {
  const key = String(styleId || "glass_pill").trim().toLowerCase();
  return SUBTITLE_SKIN_PRESETS[key] || SUBTITLE_SKIN_PRESETS.glass_pill;
}
