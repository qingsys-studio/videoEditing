/**
 * 物理音效事件发射器（SfxEmitter）。
 * 根据运镜原语、舞台容器的弹簧峰值帧 / 光标点击帧 / 转场帧，自动计算精确时间偏移的
 * 物理反馈音效，并与蓝图声明的 sfx_cues 智能合并去重。
 */

import type { SfxCue, ShotSpecInput } from "../types.js";

function clampOffset(sec: number, durationSec: number): number {
  const safe = Math.max(0, Math.min(Math.max(0, durationSec - 0.05), sec));
  return Math.round(safe * 1000) / 1000;
}

export function computeCraftSfxCues(spec: ShotSpecInput): SfxCue[] {
  const duration = Math.max(0.5, Number(spec.duration_sec || 2.0));
  const fps = Math.max(1, Number(spec.fps || 24));
  const ms = spec.motion_spec || {};
  const rig = String(ms.camera_rig || "spring_dolly_in").toLowerCase();
  const container = String(ms.stage_container || "kinetic_headline").toLowerCase();

  const generated: SfxCue[] = [];

  // 1. 根据运镜原语发射对应物理动效音
  if (rig === "whip_pan") {
    generated.push({ type: "whoosh", offset_sec: clampOffset(0.04, duration), volume: 0.78 });
  } else if (rig === "orbit_reveal") {
    generated.push({ type: "whoosh", offset_sec: clampOffset(0.06, duration), volume: 0.72 });
    generated.push({ type: "chime_resolve", offset_sec: clampOffset(duration * 0.42, duration), volume: 0.55 });
  } else if (rig === "spring_dolly_in") {
    // 弹簧加速度峰值约在 3 帧处
    generated.push({ type: "bass_drop", offset_sec: clampOffset(3 / fps, duration), volume: 0.82 });
  } else if (rig === "match_cut") {
    generated.push({ type: "whoosh", offset_sec: 0.0, volume: 0.75 });
  } else if (rig === "macro_cursor_focus") {
    // 光标弹簧飞入并在 42% 时长处精准点击
    generated.push({ type: "whoosh", offset_sec: clampOffset(0.08, duration), volume: 0.55 });
    generated.push({ type: "ui_click", offset_sec: clampOffset(duration * 0.42, duration), volume: 0.85 });
  }

  // 2. 根据舞台容器补充关键交互反馈
  if (container === "particle_metaphor") {
    generated.push({ type: "bass_drop", offset_sec: clampOffset(duration * 0.35, duration), volume: 0.85 });
  } else if (container === "macro_magnifier") {
    generated.push({ type: "ui_click", offset_sec: clampOffset(duration * 0.42, duration), volume: 0.85 });
  } else if (container === "kinetic_headline") {
    generated.push({ type: "chime_resolve", offset_sec: clampOffset(duration * 0.65, duration), volume: 0.5 });
  }

  // 3. 与蓝图显式声明的 sfx_cues 智能合并（蓝图声明优先，同类型且时间差 < 0.25s 自动去重）
  const blueprintCues: SfxCue[] = Array.isArray(ms.sfx_cues)
    ? ms.sfx_cues
        .filter((c) => c && typeof c.type === "string" && c.type.trim().length > 0)
        .map((c) => ({
          type: c.type.trim(),
          offset_sec: clampOffset(Number(c.offset_sec || 0), duration),
          volume: c.volume !== undefined ? Number(c.volume) : 0.8,
          ...(c.path ? { path: c.path } : {}),
        }))
    : [];

  const merged: SfxCue[] = [...blueprintCues];
  for (const cand of generated) {
    const duplicate = merged.some(
      (ex) => ex.type === cand.type && Math.abs(ex.offset_sec - cand.offset_sec) < 0.25
    );
    if (!duplicate) {
      merged.push(cand);
    }
  }

  merged.sort((a, b) => a.offset_sec - b.offset_sec);
  return merged;
}
