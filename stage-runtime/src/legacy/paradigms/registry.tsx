/**
 * 统一视觉表达范式注册表（2D 像素级锐利 + 2.5D 破屏交互 + 真 Three.js 3D + 殿堂级 GLSL 电影造景）：
 * 新增任何视觉范式只需新增 1 个独立组件文件并在此登记 1 行，完全模块化零耦合。
 */

import type React from "react";
import { AuroraFlareStage } from "../cinema/AuroraFlareStage.js";
import { BlackHoleCinemaStage } from "../cinema/BlackHoleCinemaStage.js";
import { RainGlassBokehStage } from "../cinema/RainGlassBokehStage.js";
import { SnowGodrays3D } from "../cinema/SnowGodrays3D.js";
import { StudioPbrShowcase3D } from "../cinema/StudioPbrShowcase3D.js";
import { EditorialPaperCanvas2D } from "../cinema_v2/EditorialPaperCanvas2D.js";
import { InfiniteCanvasStage } from "../cinema_v2/InfiniteCanvasStage.js";
import { ROIRevealStage2D } from "../cinema_v2/ROIRevealStage2D.js";
import { SplitScanStage } from "../cinema_v2/SplitScanStage.js";
import { GreatCircleGlobe3D } from "../procedural3d/GreatCircleGlobe3D.js";
import { ProceduralVoxelBuilder3D } from "../procedural3d/ProceduralVoxelBuilder3D.js";
import { CinemaCorridor3D } from "../craft3d/CinemaCorridor3D.js";
import { VoxelWorld3D } from "../craft3d/VoxelWorld3D.js";
import { CollageBoard2D } from "./CollageBoard2D.js";
import { ComicPanel2D } from "./ComicPanel2D.js";
import { CrispUiShowcase2D } from "./CrispUiShowcase2D.js";
import { DataMetricStory2D } from "./DataMetricStory2D.js";
import { DiagramCanvas2D } from "./DiagramCanvas2D.js";
import { KineticTypeStage2D } from "./KineticTypeStage2D.js";
import { LaserPrismStage2D } from "./LaserPrismStage2D.js";
import { UiPopout25D } from "./UiPopout25D.js";
import { VoxelShowcase2D } from "./VoxelShowcase2D.js";
import { ZenInkStage2D } from "./ZenInkStage2D.js";
import type { ParadigmSceneProps } from "./types.js";

export const PARADIGM_2D_REGISTRY: Record<string, React.FC<ParadigmSceneProps>> = {
  diagram_canvas: DiagramCanvas2D,
  collage_board: CollageBoard2D,
  crisp_ui: CrispUiShowcase2D,
  crisp_ui_showcase: CrispUiShowcase2D,
  comic_panel: ComicPanel2D,
  kinetic_type: KineticTypeStage2D,
  data_story: DataMetricStory2D,
  voxel_stage: VoxelShowcase2D,
  laser_prism: LaserPrismStage2D,
  zen_ink: ZenInkStage2D,
  ui_popout_25d: UiPopout25D,
  cinema_corridor_3d: CinemaCorridor3D,
  voxel_world_3d: VoxelWorld3D,
  blackhole_cinema: BlackHoleCinemaStage,
  rain_glass_bokeh: RainGlassBokehStage,
  snow_godrays_3d: SnowGodrays3D,
  aurora_flare_cinema: AuroraFlareStage,
  studio_pbr_showcase: StudioPbrShowcase3D,
  infinite_canvas: InfiniteCanvasStage,
  split_scan_ar: SplitScanStage,
  roi_reveal_2d: ROIRevealStage2D,
  editorial_paper_canvas: EditorialPaperCanvas2D,
  voxel_scene_builder_3d: ProceduralVoxelBuilder3D,
  great_circle_globe_3d: GreatCircleGlobe3D,
};

export function resolve2DParadigm(stageContainer?: string): React.FC<ParadigmSceneProps> | null {
  const key = String(stageContainer || "").trim().toLowerCase();
  return PARADIGM_2D_REGISTRY[key] || null;
}
