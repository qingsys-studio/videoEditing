<script setup lang="ts">
import { ref, watch } from "vue";
import type { EditBlueprint, FxStyleItem } from "../api/studio";
import DirectorTreatmentCard from "./cinema/DirectorTreatmentCard.vue";
import ShotRefineDrawer from "./cinema/ShotRefineDrawer.vue";

const props = defineProps<{
  blueprint: EditBlueprint;
  fxStyles: FxStyleItem[];
  canApprove: boolean;
  canRerenderShot?: boolean;
  busy: boolean;
}>();

const colorThemeOptions = [
  { id: "obsidian_neon_dark", label: "深空霓虹蓝" },
  { id: "amber_tension", label: "警戒琥珀红" },
  { id: "emerald_telemetry", label: "遥测信号绿" },
  { id: "solar_gold_climax", label: "高能耀金" },
];

function getBeatColorTheme(beat: any): string {
  return String(beat?.color_theme || beat?.lookdev_preset || "obsidian_neon_dark");
}

function setBeatColorTheme(beat: any, val: string) {
  beat.color_theme = val;
  beat.lookdev_preset = val;
}

const emit = defineEmits<{
  (e: "save-blueprint", blueprint: EditBlueprint): void;
  (e: "approve-render", blueprint: EditBlueprint): void;
  (e: "rerender-shot", shotId: string): void;
}>();

const draft = ref<EditBlueprint>(JSON.parse(JSON.stringify(props.blueprint)));
const expandedRefineShotId = ref<string>("");

watch(
  () => props.blueprint,
  (val) => {
    draft.value = JSON.parse(JSON.stringify(val));
  },
  { deep: true }
);

function getBeatNarration(beatId: string): string {
  const beat = (draft.value.beats || []).find((b) => b.beat_id === beatId);
  return beat?.narration_text || "";
}

function setBeatNarration(beatId: string, val: string) {
  const beat = (draft.value.beats || []).find((b) => b.beat_id === beatId);
  if (beat) beat.narration_text = val;
}

function getShotAssetsLabel(shot: any): string {
  const p = shot.motion_spec?.props || {};
  if (Array.isArray(p.screenshot_assets) && p.screenshot_assets.length) {
    return p.screenshot_assets.join(", ");
  }
  if (p.screenshot_asset) return String(p.screenshot_asset);
  if (shot.source_asset) return String(shot.source_asset);
  return "纯 3D 程序化场景";
}

function syncDuration(shot: any, val: number) {
  const d = Math.max(0.8, Number(val) || 2.0);
  shot.duration_sec = d;
  shot.timeline_duration_sec = d;
}
</script>

<template>
  <div class="bp-card">
    <div class="bp-header">
      <div>
        <span class="bp-badge">STAGE 2 · 分镜蓝图审批卡片</span>
        <span class="bp-sub">
          共 {{ draft.beats?.length || 0 }} 幕 / {{ draft.assembly_plan?.shots?.length || 0 }} 镜（可直接微调后放行渲染）
        </span>
      </div>
      <div class="bp-actions">
        <button class="btn-secondary" :disabled="busy" @click="emit('save-blueprint', draft)">
          保存微调
        </button>
        <button
          class="btn-approve"
          :disabled="busy || !canApprove"
          @click="emit('approve-render', draft)"
        >
          确认分镜并开始渲染 ▶
        </button>
      </div>
    </div>

    <!-- 电影工业导演阐述卡片 -->
    <DirectorTreatmentCard :treatment="(draft as any).director_treatment || null" />

    <!-- AI 风格选型推理 -->
    <div v-if="draft.style_reasoning" class="reasoning-box">
      <span class="reasoning-label">AI 风格推理</span>
      <span class="reasoning-text">{{ draft.style_reasoning }}</span>
    </div>

    <!-- 每幕口播文案 -->
    <div v-if="draft.beats?.length" class="beats-box">
      <div v-for="beat in draft.beats" :key="beat.beat_id" class="beat-item">
        <div class="beat-meta">
          <span class="mono">{{ beat.beat_id }}</span>
          <select
            class="theme-select"
            :value="getBeatColorTheme(beat)"
            @change="setBeatColorTheme(beat, ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="ct in colorThemeOptions" :key="ct.id" :value="ct.id">
              {{ ct.label }}
            </option>
          </select>
        </div>
        <input
          type="text"
          class="narration-input"
          :value="getBeatNarration(beat.beat_id)"
          placeholder="本幕广告口播文案（Stage 2.5 自动 TTS 配音并校准镜头时长）"
          @input="setBeatNarration(beat.beat_id, ($event.target as HTMLInputElement).value)"
        />
      </div>
    </div>

    <!-- 镜头明细列表 -->
    <div class="shots-list">
      <div v-for="(shot, idx) in draft.assembly_plan?.shots || []" :key="shot.shot_id" class="shot-row">
        <div class="shot-top">
          <span class="shot-idx">#{{ idx + 1 }}</span>
          <span class="mono shot-id">{{ shot.shot_id }}</span>
          <span class="shot-container">{{ shot.motion_spec?.stage_container || shot.shot_kind }}</span>
          <span class="shot-asset" :title="getShotAssetsLabel(shot)">{{ getShotAssetsLabel(shot) }}</span>
        </div>
        <div class="shot-controls">
          <label>
            时长(s)
            <input
              type="number"
              step="0.2"
              min="0.8"
              :value="shot.duration_sec ?? shot.timeline_duration_sec ?? 2.5"
              @change="syncDuration(shot, Number(($event.target as HTMLInputElement).value))"
            />
          </label>
          <label class="fx-select">
            特效风格 (FX Style)
            <select
              :value="shot.motion_spec?.fx_style || ''"
              @change="
                shot.motion_spec = shot.motion_spec || {};
                shot.motion_spec.fx_style = ($event.target as HTMLSelectElement).value;
              "
            >
              <option value="">跟随全局主风格</option>
              <option v-for="fx in fxStyles" :key="fx.id" :value="fx.id">
                {{ fx.display_name }} ({{ fx.id }})
              </option>
            </select>
          </label>
          <button
            type="button"
            class="btn-rerender"
            :disabled="busy"
            title="展开电影语法、程序转译解释并一句话精调本镜"
            @click="expandedRefineShotId = expandedRefineShotId === shot.shot_id ? '' : shot.shot_id"
          >
            {{ expandedRefineShotId === shot.shot_id ? "收起精调" : "🎬 导演精调" }}
          </button>
          <button
            v-if="canRerenderShot"
            type="button"
            class="btn-rerender"
            :disabled="busy"
            title="仅清除该镜缓存并重新渲染该镜后快速封装成片"
            @click="emit('rerender-shot', shot.shot_id)"
          >
            单镜重渲
          </button>
        </div>
        <ShotRefineDrawer
          v-if="expandedRefineShotId === shot.shot_id"
          :shot="shot"
          @refined="emit('save-blueprint', draft)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.bp-card {
  margin-top: 10px;
  background: rgba(13, 19, 31, 0.92);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bp-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.bp-badge {
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
  margin-right: 8px;
}

.bp-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.bp-actions {
  display: flex;
  gap: 8px;
}

.btn-secondary {
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
}

.btn-approve {
  padding: 6px 12px;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--success);
  color: #052e16;
  font-weight: 700;
  font-size: 12px;
}

.btn-approve:disabled,
.btn-secondary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.beats-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.beat-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.beat-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 170px;
}

.mono {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-secondary);
}

.theme-select {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 4px;
  background: rgba(56, 189, 248, 0.12);
  border: 1px solid rgba(56, 189, 248, 0.25);
  color: var(--accent);
}

.narration-input {
  flex: 1;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 5px 8px;
  font-size: 12px;
}

.shots-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.shot-row {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.shot-top {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.shot-idx {
  font-weight: 700;
  color: var(--accent);
}

.shot-container {
  font-size: 11px;
  color: var(--text-secondary);
  background: rgba(56, 189, 248, 0.12);
  padding: 1px 6px;
  border-radius: 4px;
}

.shot-asset {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-muted);
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shot-controls {
  display: flex;
  align-items: center;
  gap: 12px;
}

.shot-controls label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--text-muted);
}

.shot-controls input[type="number"] {
  width: 68px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  padding: 4px 6px;
  font-size: 12px;
}

.fx-select {
  flex: 1;
}

.fx-select select {
  flex: 1;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  padding: 4px 8px;
  font-size: 12px;
}

.reasoning-box {
  background: rgba(56, 189, 248, 0.08);
  border: 1px solid rgba(56, 189, 248, 0.28);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  font-size: 12px;
  line-height: 1.5;
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.reasoning-label {
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 700;
  color: #081221;
  background: var(--accent);
  padding: 2px 6px;
  border-radius: 4px;
  margin-top: 2px;
}

.reasoning-text {
  color: var(--text-primary);
}

.btn-rerender {
  flex-shrink: 0;
  padding: 4px 9px;
  border-radius: 4px;
  border: 1px solid rgba(245, 158, 11, 0.45);
  background: rgba(245, 158, 11, 0.14);
  color: var(--warning);
  font-size: 11px;
  font-weight: 600;
}

.btn-rerender:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
