import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "../bridge/remotion-shim";
import type { LookdevPipelineKind } from "./core/graphics/LookDevHost";
import { CutTransitionLayer } from "./core/CutTransitionLayer";
import { resolveStageComponent, resolveSubtitleSkinSpec } from "./core/RuntimeResolver";
import { SubtitleOverlay2D } from "./legacy/subtitles/SubtitleOverlay2D";
import type { ShotSpecInput } from "./legacy/types";
import { ComposableWorld3D, WorldEntitySpec } from "./world/ComposableWorld3D";
import { DiagramEdgeSpec, DiagramNodeSpec, InfiniteDiagramCanvas2D } from "./world/InfiniteDiagramCanvas2D";
import { MeadowMood, PastoralMeadow3D } from "./world/PastoralMeadow3D";
import { SharpUiFocusStage2D } from "./world/SharpUiFocusStage2D";

export interface WorldSpecOverlay {
  track_type: string;
  t_start: number;
  t_end: number;
  style_id?: string;
  props?: Record<string, unknown>;
}

export interface WorldSpecCut {
  cut_id: string;
  scene_id: string;
  t_start: number;
  t_end: number;
  target_entity?: string | null;
  framing?: string;
  trajectory?: string;
  transition_in?: string;
}

export interface WorldSpecScene {
  id: string;
  lookdev?: {
    pipeline?: LookdevPipelineKind;
    internal_resolution?: [number, number];
    profile_rig?: string;
  };
  entities?: WorldEntitySpec[];
  simulation?: {
    stepped_actor_fps?: number | null;
    tracks?: Array<Record<string, unknown>>;
  };
}

export interface WorldSpecPayload {
  schema_version: string;
  mode?: string;
  canvas?: { width?: number; height?: number; fps?: number; background?: string };
  assets?: Record<string, { asset_id?: string; relative_path?: string; kind?: string }>;
  scenes?: WorldSpecScene[];
  cuts?: WorldSpecCut[];
  overlay_tracks?: WorldSpecOverlay[];
}

function resolveAssetUrl(assetBaseUrl: string, relPath?: string): string | undefined {
  if (!relPath) return undefined;
  if (/^https?:\/\//i.test(relPath) || relPath.startsWith("data:")) return relPath;
  const cleanBase = assetBaseUrl.replace(/\/+$/, "");
  const cleanRel = relPath.replace(/^\/+/, "");
  return cleanBase ? `${cleanBase}/${cleanRel}` : cleanRel;
}

export const WorldSpecPlayer: React.FC<{
  worldSpec: WorldSpecPayload;
  assetBaseUrl: string;
}> = ({ worldSpec, assetBaseUrl }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const timeSec = frame / Math.max(1, fps);

  const cuts = worldSpec.cuts ?? [];
  const activeCut =
    cuts.find((c) => timeSec >= c.t_start && timeSec < c.t_end) ??
    cuts[cuts.length - 1];
  const activeScene = (worldSpec.scenes ?? []).find((s) => s.id === activeCut?.scene_id);
  const entities = activeScene?.entities ?? [];
  const primaryEntity = entities[0];
  const entityProps = primaryEntity?.props ?? {};
  const pipeline: LookdevPipelineKind = activeScene?.lookdev?.pipeline ?? "sharp_2d";
  const cutStart = activeCut?.t_start ?? 0;
  const cutEnd = activeCut?.t_end ?? Math.max(3, timeSec + 1);

  const allSubTracks = (worldSpec.overlay_tracks ?? []).filter((o) => o.track_type === "subtitle");
  const activeHeadline = (worldSpec.overlay_tracks ?? []).find(
    (o) => o.track_type === "headline" && timeSec >= o.t_start && timeSec < o.t_end
  );
  const activeSub = allSubTracks.find((o) => timeSec >= o.t_start && timeSec < o.t_end);
  const subStyleId = String(activeSub?.style_id || allSubTracks[0]?.style_id || "glass_pill");
  const subSkin = resolveSubtitleSkinSpec(subStyleId);

  let stageNode: React.ReactNode;

  if (entityProps.story_stage === "pastoral_meadow") {
    stageNode = (
      <PastoralMeadow3D
        mood={(entityProps.mood as MeadowMood) || "morning"}
        cutStartSec={cutStart}
        cutEndSec={cutEnd}
      />
    );
  } else if (primaryEntity?.actor_type === "diagram_2d") {
    stageNode = (
      <InfiniteDiagramCanvas2D
        title={String(activeHeadline?.props?.text || entityProps.title || "逻辑图解与架构推演")}
        background={worldSpec.canvas?.background || "#090d16"}
        nodes={(entityProps.nodes as DiagramNodeSpec[]) || []}
        edges={(entityProps.edges as DiagramEdgeSpec[]) || []}
        cutStartSec={cutStart}
        cutEndSec={cutEnd}
      />
    );
  } else if (primaryEntity?.actor_type === "ui_sequence" && !entityProps.legacy_stage_container) {
    const assetRefs = Array.isArray(entityProps.asset_refs) ? (entityProps.asset_refs as string[]) : [];
    const firstAsset = assetRefs.length > 0 ? worldSpec.assets?.[assetRefs[0]] : undefined;
    const mediaUrl = resolveAssetUrl(assetBaseUrl, firstAsset?.relative_path || (entityProps.image_url as string | undefined));
    const bbox = Array.isArray(entityProps.focus_bbox) && entityProps.focus_bbox.length === 4
      ? (entityProps.focus_bbox as [number, number, number, number])
      : null;
    stageNode = (
      <SharpUiFocusStage2D
        title={String(activeHeadline?.props?.text || entityProps.title || "高清产品交互演示")}
        badge={String(entityProps.badge || "SHARP 2D · PIXEL-PERFECT")}
        imageUrl={mediaUrl}
        focusBbox={bbox}
        background={worldSpec.canvas?.background || "#0b101b"}
        accentColor={String(entityProps.accent_color || "#38bdf8")}
        cutStartSec={cutStart}
        cutEndSec={cutEnd}
      />
    );
  } else if (
    !entityProps.legacy_stage_container &&
    (pipeline === "pixel_3d" || pipeline === "toon_anime" || pipeline === "blueprint_wireframe" || pipeline === "industrial_pbr")
  ) {
    stageNode = (
      <ComposableWorld3D
        pipeline={pipeline}
        internalResolution={activeScene?.lookdev?.internal_resolution}
        background={worldSpec.canvas?.background}
        entities={entities}
        steppedActorFps={activeScene?.simulation?.stepped_actor_fps}
        trajectory={activeCut?.trajectory || "orbit"}
        cutStartSec={cutStart}
        cutEndSec={cutEnd}
      />
    );
  } else {
    const assetRefs = Array.isArray(entityProps.asset_refs) ? (entityProps.asset_refs as string[]) : [];
    const firstAsset = assetRefs.length > 0 ? worldSpec.assets?.[assetRefs[0]] : undefined;
    const mediaUrl = resolveAssetUrl(assetBaseUrl, firstAsset?.relative_path);
    const stageId = String(entityProps.legacy_stage_container || "roi_reveal_2d");
    const resolved = resolveStageComponent(stageId);
    const StageComp = resolved.component;

    const legacyShotSpec: ShotSpecInput = {
      shot_id: activeCut?.cut_id || "S01",
      duration_sec: Math.max(0.5, cutEnd - cutStart),
      width,
      height,
      fps,
      headline: String(activeHeadline?.props?.text || entityProps.headline || ""),
      subtitle: "",
      fx_style: String(entityProps.fx_style || "auto"),
      media_data_uri: mediaUrl,
      motion_spec: {
        stage_container: resolved.canonicalId,
        camera_motion: activeCut?.framing || "establishing_wide",
        transition_in: activeCut?.transition_in || "none",
      },
    };
    stageNode = <StageComp spec={legacyShotSpec} />;
  }

  // 全量对接 SubtitleOverlay2D 多皮肤字幕系统（严禁写死黑底胶囊）
  const subtitleHostSpec = {
    shot_id: activeCut?.cut_id || "S01",
    duration_sec: Math.max(1, cutEnd),
    width,
    height,
    fps,
    subtitle_overlay: {
      enabled: allSubTracks.length > 0,
      style_id: subStyleId,
      font_size: subSkin.font_size,
      effect: subSkin.effect,
      style_spec: subSkin,
      cues: allSubTracks.map((o) => ({
        text: String(o.props?.text || ""),
        start: o.t_start,
        end: o.t_end,
      })),
    },
  } as unknown as ShotSpecInput;

  return (
    <AbsoluteFill style={{ background: worldSpec.canvas?.background || "#090e18" }}>
      <CutTransitionLayer
        transitionIn={activeCut?.transition_in}
        localTimeSec={Math.max(0, timeSec - cutStart)}
        accentColor={subSkin.accent_color}
      >
        {stageNode}
      </CutTransitionLayer>
      <SubtitleOverlay2D spec={subtitleHostSpec} />
    </AbsoluteFill>
  );
};
