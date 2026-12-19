/**
 * 正交去模板化构图基因 & 真实音乐节拍脉冲计算器（layoutVariants）：
 * 1. 让同一个视觉范式在每次创作时都能切换构图骨架（左图右字 / 右图左字 / 居中画中画 / 对角错落）
 *    与动态配色基因，彻底消灭“相近风格高度雷同”的模板感；
 * 2. 读取后端注入的真实 BGM 节拍时间点 `beat_times_sec[]`，计算每帧毫秒级音频律动脉冲 `beatPulse (0..1)`。
 */

import type { ShotSpecInput } from "../types.js";

export type LayoutVariant = "split_left" | "split_right" | "center_hero" | "diagonal_float";

export interface DynamicPalette {
  accent: string;
  secondary: string;
  highlight: string;
}

const LASER_PALETTES: DynamicPalette[] = [
  { accent: "#38BDF8", secondary: "#C084FC", highlight: "#F472B6" },
  { accent: "#22D3EE", secondary: "#BEF264", highlight: "#38BDF8" },
  { accent: "#F472B6", secondary: "#818CF8", highlight: "#FDE047" },
  { accent: "#34D399", secondary: "#38BDF8", highlight: "#A78BFA" },
];

const ZEN_SEALS = ["映像", "匠心", "山河", "清风", "意境"];

/** 根据 shot_id 与可选 seed 稳定哈希出非重复索引 */
export function hashSeed(raw: string): number {
  let h = 2166136261;
  for (let i = 0; i < raw.length; i++) {
    h ^= raw.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

/** 解析当前镜头的正交构图骨架变体 */
export function resolveLayoutVariant(spec: ShotSpecInput): LayoutVariant {
  const props = spec.motion_spec?.props || {};
  const explicit = String(props.layout_variant || "").trim().toLowerCase();
  if (explicit === "split_left" || explicit === "split_right" || explicit === "center_hero" || explicit === "diagonal_float") {
    return explicit;
  }
  const seedKey = `${spec.shot_id || "S01"}-${props.headline || ""}-${props.palette_seed || ""}`;
  const variants: LayoutVariant[] = ["split_left", "split_right", "center_hero", "diagonal_float"];
  return variants[hashSeed(seedKey) % variants.length];
}

export function resolveLaserPalette(spec: ShotSpecInput): DynamicPalette {
  const props = spec.motion_spec?.props || {};
  const seedKey = `${spec.shot_id || "S01"}-${props.palette_seed || props.headline || ""}`;
  return LASER_PALETTES[hashSeed(seedKey) % LASER_PALETTES.length];
}

export function resolveZenSeal(spec: ShotSpecInput): string {
  const props = spec.motion_spec?.props || {};
  if (typeof props.seal_text === "string" && props.seal_text.trim()) {
    return props.seal_text.trim().slice(0, 2);
  }
  const seedKey = `${spec.shot_id || "S01"}-${props.headline || ""}`;
  return ZEN_SEALS[hashSeed(seedKey) % ZEN_SEALS.length];
}

/**
 * 计算当前帧的真实音乐节拍脉冲（0..1）：
 * 优先消费后端 beat_detector 注入的 `props.beat_times_sec`；若无则按 `props.bgm_bpm`（默认 120 BPM）回退。
 */
export function computeBeatPulse(frame: number, fps: number, spec: ShotSpecInput): number {
  const t = frame / Math.max(1, fps);
  const props = spec.motion_spec?.props || {};
  const rawBeats = props.beat_times_sec;
  const shotOffset = Number(props.shot_start_sec || 0);
  const absT = t + shotOffset;

  if (Array.isArray(rawBeats) && rawBeats.length > 0) {
    let minDelta = 999;
    for (let i = 0; i < rawBeats.length; i++) {
      const bt = Number(rawBeats[i]);
      if (!Number.isFinite(bt)) continue;
      const d = absT - bt;
      if (d >= -0.02 && d < 0.28 && Math.abs(d) < minDelta) {
        minDelta = Math.abs(d);
      }
    }
    if (minDelta < 0.28) {
      return Math.max(0, Math.exp(-minDelta * 12.0));
    }
    return 0.08 + 0.06 * Math.sin(t * 4.0);
  }

  const bpm = Math.max(60, Math.min(180, Number(props.bgm_bpm || 118)));
  const beatInterval = 60 / bpm;
  const phase = (absT % beatInterval) / beatInterval;
  return Math.exp(-phase * 6.5);
}
