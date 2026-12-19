/**
 * MotionStudio 与 Video Editing Workflow Stage 4.5 对齐的共享契约类型定义。
 */

export type StageContainerType =
  | "diagram_canvas"
  | "collage_board"
  | "crisp_ui"
  | "comic_panel"
  | "particle_metaphor"
  | "glass_browser_3d"
  | "device_mockup_float"
  | "macro_magnifier"
  | "multi_screen_cascade"
  | "kinetic_headline";

export type CameraRigType =
  | "spring_dolly_in"
  | "orbit_reveal"
  | "whip_pan"
  | "match_cut"
  | "macro_cursor_focus";

export type LookDevPresetType =
  | "obsidian_neon_dark"
  | "amber_tension"
  | "emerald_telemetry"
  | "solar_gold_climax"
  | "atelier_minimal_light"
  | "alabaster_studio_minimal";

export interface SfxCue {
  type: string;
  offset_sec: number;
  volume?: number;
  path?: string;
}

export interface MotionSpecProps {
  headline?: string;
  title?: string;
  subtext?: string;
  accent_color?: string;
  color_theme?: string;
  screenshot_asset?: string;
  screenshot_assets?: string[];
  /** 由 cli.mjs 自动将本地截图转码注入的 DataURL */
  screenshot_data_url?: string;
  screenshot_data_urls?: string[];
  metric_value?: number;
  metric_suffix?: string;
  metric_label?: string;
  focus_x?: number; // 0..1
  focus_y?: number; // 0..1
  [key: string]: unknown;
}

export interface FxPresetConfig {
  id?: string;
  palette?: {
    bg?: string;
    accent?: string;
    secondary?: string;
    text?: string;
    subtext?: string;
    backdrop?: string;
  };
  physics?: {
    damping?: number;
    stiffness?: number;
    mass?: number;
  };
  scene?: {
    bg_geometry?: string;
    particle_mode?: string;
    particle_count?: number;
    bloom_intensity?: number;
    bloom_threshold?: number;
    chromatic_offset?: number;
    noise_opacity?: number;
    vignette_darkness?: number;
  };
}

export interface MotionSpec {
  template_id?: string;
  visual_metaphor?: string;
  stage_container?: StageContainerType | string;
  camera_rig?: CameraRigType | string;
  lookdev_preset?: LookDevPresetType | string;
  fx_style?: string;
  alpha?: boolean;
  props?: MotionSpecProps;
  sfx_cues?: SfxCue[];
}

export interface ShotSpecInput {
  shot_id: string;
  beat_id?: string;
  width: number;
  height: number;
  fps: number;
  duration_sec: number;
  media_input?: string;
  reserve_subtitle_zone?: boolean;
  fx_style?: string;
  fx_preset?: FxPresetConfig;
  motion_spec: MotionSpec;
}
