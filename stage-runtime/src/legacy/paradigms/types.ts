/**
 * 2D 锐利视觉范式层统一契约类型（与 WebGL 3D 管线完全解耦）。
 */

import type { ShotSpecInput } from "../types.js";

export const FONT_SANS = '"Inter", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif';
export const FONT_MONO = '"JetBrains Mono", "Fira Code", "Consolas", monospace';
export const FONT_SERIF = '"Georgia", "Noto Serif SC", "Songti SC", serif';

export interface DiagramNode {
  id: string;
  label: string;
  detail?: string;
  badge?: string;
  /** 归一化坐标 0..1，留空时自动网格/树形排布 */
  x?: number;
  y?: number;
  highlight?: boolean;
  image_url?: string;
}

export interface DiagramEdge {
  from: string;
  to: string;
  label?: string;
}

export interface ParadigmSceneProps {
  spec: ShotSpecInput;
}

export function extractScreenshotUrls(spec: ShotSpecInput): string[] {
  const props = spec.motion_spec?.props || {};
  const list: string[] = [];
  if (Array.isArray(props.screenshot_data_urls)) {
    for (const u of props.screenshot_data_urls) {
      if (typeof u === "string" && u.trim()) list.push(u.trim());
    }
  }
  if (typeof props.screenshot_data_url === "string" && props.screenshot_data_url.trim()) {
    if (!list.includes(props.screenshot_data_url.trim())) {
      list.unshift(props.screenshot_data_url.trim());
    }
  }
  return list;
}
