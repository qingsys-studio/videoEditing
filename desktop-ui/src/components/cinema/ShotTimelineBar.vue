<script setup lang="ts">
import { computed, ref } from "vue";
import ShotRefineDrawer, { type CinemaShotInfo } from "./ShotRefineDrawer.vue";

interface BlueprintShot extends CinemaShotInfo {
  timeline_duration_sec?: number;
  shot_kind?: string;
  motion_spec?: {
    stage_container?: string;
    props?: Record<string, unknown>;
  };
}

interface TimelineSegment {
  shot: BlueprintShot;
  index: number;
  shortId: string;
  startSec: number;
  endSec: number;
  durationSec: number;
  widthPct: number;
  stageLabel: string;
  toneClass: string;
}

const props = defineProps<{
  blueprint: Record<string, unknown> | null;
  currentTimeSec: number;
  totalDurationSec: number;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  (e: "seek", sec: number): void;
  (e: "rerender-shot", shotId: string): void;
  (e: "refined", message: string): void;
}>();

const selectedShotId = ref<string>("");

function classifyTone(container: string, shotKind: string): string {
  const c = container.toLowerCase();
  if (shotKind === "footage") return "tone-footage";
  if (c.includes("voxel") || c.includes("globe") || c.includes("studio") || c.includes("3d")) return "tone-3d";
  if (c.includes("roi") || c.includes("popout") || c.includes("crisp")) return "tone-roi";
  if (c.includes("split") || c.includes("scan")) return "tone-scan";
  return "tone-editorial";
}

function shortStageName(container: string, shotKind: string): string {
  if (shotKind === "footage") return "实拍/录屏";
  const map: Record<string, string> = {
    voxel_scene_builder_3d: "3D体素搭建",
    great_circle_globe_3d: "3D地球航线",
    studio_pbr_showcase: "3D棚拍展台",
    roi_reveal_2d: "ROI演活",
    editorial_paper_canvas: "暖白手稿",
    split_scan_ar: "代码扫描",
    infinite_canvas: "无限画布",
    diagram_canvas: "逻辑图解",
    crisp_ui: "高清UI",
    kinetic_type: "动力学大字",
  };
  return map[container] || container || "动效镜头";
}

const segments = computed<TimelineSegment[]>(() => {
  const plan = (props.blueprint?.assembly_plan as { shots?: BlueprintShot[] } | undefined) || {};
  const rawShots = Array.isArray(plan.shots) ? plan.shots : [];
  if (!rawShots.length) return [];

  let cursor = 0;
  const list = rawShots.map((shot, idx) => {
    const dur = Math.max(0.4, Number(shot.timeline_duration_sec || 2.0));
    const startSec = cursor;
    cursor += dur;
    const container = String(shot.motion_spec?.stage_container || "");
    const shotKind = String(shot.shot_kind || "motion_graphic");
    return {
      shot,
      index: idx,
      shortId: `S${String(idx + 1).padStart(2, "0")}`,
      startSec,
      endSec: cursor,
      durationSec: dur,
      widthPct: 0,
      stageLabel: shortStageName(container, shotKind),
      toneClass: classifyTone(container, shotKind),
    };
  });

  const total = Math.max(0.1, cursor);
  return list.map((seg) => ({
    ...seg,
    widthPct: Math.max(4, (seg.durationSec / total) * 100),
  }));
});

const plannedTotalSec = computed(() => {
  const last = segments.value[segments.value.length - 1];
  return last ? last.endSec : Math.max(1, props.totalDurationSec || 1);
});

const playheadPct = computed(() => {
  const denom = Math.max(0.1, props.totalDurationSec || plannedTotalSec.value);
  return Math.max(0, Math.min(100, (props.currentTimeSec / denom) * 100));
});

const activePlayingId = computed(() => {
  const t = props.currentTimeSec;
  const hit = segments.value.find((s) => t >= s.startSec && t < s.endSec);
  return hit?.shot.shot_id || segments.value[segments.value.length - 1]?.shot.shot_id || "";
});

const selectedSegment = computed(() =>
  segments.value.find((s) => s.shot.shot_id === selectedShotId.value) || null
);

function handleSelectSegment(seg: TimelineSegment) {
  emit("seek", Math.round((seg.startSec + 0.05) * 100) / 100);
  selectedShotId.value = selectedShotId.value === seg.shot.shot_id ? "" : seg.shot.shot_id;
}

function handleRefined(msg: string) {
  emit("refined", msg);
}
</script>

<template>
  <div v-if="segments.length > 0" class="shot-timeline-wrap">
    <div class="tl-header">
      <span class="tl-title">可视化镜头时间条（点击任意镜头跳播并精调返修）</span>
      <span class="tl-time">{{ currentTimeSec.toFixed(1) }}s / {{ plannedTotalSec.toFixed(1) }}s</span>
    </div>

    <div class="tl-track">
      <button
        v-for="seg in segments"
        :key="seg.shot.shot_id"
        type="button"
        class="tl-seg"
        :class="[
          seg.toneClass,
          {
            playing: activePlayingId === seg.shot.shot_id,
            selected: selectedShotId === seg.shot.shot_id,
          },
        ]"
        :style="{ width: `${seg.widthPct}%` }"
        :title="`${seg.shortId} (${seg.shot.shot_id}) · ${seg.stageLabel} · ${seg.startSec.toFixed(1)}s-${seg.endSec.toFixed(1)}s`"
        @click="handleSelectSegment(seg)"
      >
        <span class="seg-id">{{ seg.shortId }}</span>
        <span class="seg-dur">{{ seg.durationSec.toFixed(1) }}s</span>
      </button>
      <div class="tl-playhead" :style="{ left: `${playheadPct}%` }" />
    </div>

    <div v-if="selectedSegment" class="tl-inspector">
      <div class="insp-head">
        <div class="insp-meta">
          <span class="insp-badge">{{ selectedSegment.shortId }}</span>
          <span class="insp-stage">{{ selectedSegment.stageLabel }}</span>
          <span class="insp-range">
            {{ selectedSegment.startSec.toFixed(1) }}s – {{ selectedSegment.endSec.toFixed(1) }}s
          </span>
        </div>
        <div class="insp-actions">
          <button
            type="button"
            class="btn-quick-rerender"
            :disabled="disabled"
            @click="emit('rerender-shot', selectedSegment.shot.shot_id)"
          >
            ⚡ 仅重渲本镜
          </button>
          <button type="button" class="btn-close-insp" @click="selectedShotId = ''">收起</button>
        </div>
      </div>

      <ShotRefineDrawer :shot="selectedSegment.shot" @refined="handleRefined" />
    </div>
  </div>
</template>

<style scoped>
.shot-timeline-wrap {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 9px;
  background: rgba(15, 23, 42, 0.72);
  border: 1px solid rgba(56, 189, 248, 0.22);
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.tl-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 11px;
}

.tl-title {
  color: #cbd5e1;
  font-weight: 600;
}

.tl-time {
  font-family: var(--font-mono);
  color: #7dd3fc;
  flex-shrink: 0;
}

.tl-track {
  position: relative;
  display: flex;
  width: 100%;
  height: 30px;
  gap: 2px;
  border-radius: 6px;
  overflow: hidden;
  background: rgba(2, 6, 23, 0.8);
}

.tl-seg {
  border: 1px solid transparent;
  padding: 0 3px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  line-height: 1.05;
  overflow: hidden;
  color: #f8fafc;
  transition: filter 0.14s ease, border-color 0.14s ease, transform 0.12s ease;
}

.tl-seg:hover {
  filter: brightness(1.2);
}

.tl-seg.playing {
  border-color: #f8fafc;
  box-shadow: inset 0 0 0 1px rgba(248, 250, 252, 0.7);
}

.tl-seg.selected {
  border-color: #fbbf24;
  box-shadow: inset 0 0 0 1.5px #fbbf24;
  filter: brightness(1.22);
}

.seg-id {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
}

.seg-dur {
  font-size: 9px;
  opacity: 0.8;
}

.tone-3d {
  background: linear-gradient(180deg, rgba(14, 165, 233, 0.55), rgba(3, 105, 161, 0.65));
}

.tone-roi {
  background: linear-gradient(180deg, rgba(245, 158, 11, 0.55), rgba(180, 83, 9, 0.65));
}

.tone-scan {
  background: linear-gradient(180deg, rgba(139, 92, 246, 0.55), rgba(91, 33, 182, 0.65));
}

.tone-editorial {
  background: linear-gradient(180deg, rgba(16, 185, 129, 0.5), rgba(4, 120, 87, 0.65));
}

.tone-footage {
  background: linear-gradient(180deg, rgba(244, 63, 94, 0.5), rgba(159, 18, 57, 0.65));
}

.tl-playhead {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: #ffffff;
  box-shadow: 0 0 6px rgba(255, 255, 255, 0.95);
  pointer-events: none;
}

.tl-inspector {
  margin-top: 2px;
  padding-top: 8px;
  border-top: 1px dashed rgba(148, 163, 184, 0.25);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.insp-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.insp-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
}

.insp-badge {
  font-family: var(--font-mono);
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(251, 191, 36, 0.2);
  color: #fde68a;
  border: 1px solid rgba(251, 191, 36, 0.4);
}

.insp-stage {
  color: #e2e8f0;
  font-weight: 600;
}

.insp-range {
  font-family: var(--font-mono);
  color: #94a3b8;
}

.insp-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.btn-quick-rerender {
  background: rgba(14, 165, 233, 0.2);
  border: 1px solid rgba(56, 189, 248, 0.45);
  color: #bae6fd;
  border-radius: 5px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.btn-quick-rerender:hover:not(:disabled) {
  background: rgba(14, 165, 233, 0.35);
}

.btn-close-insp {
  background: transparent;
  border: 1px solid rgba(148, 163, 184, 0.3);
  color: #94a3b8;
  border-radius: 5px;
  padding: 2px 7px;
  font-size: 11px;
  cursor: pointer;
}
</style>
