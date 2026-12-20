<script setup lang="ts">
import { ref } from "vue";

export interface DirectorTreatmentData {
  logline?: string;
  visual_motif?: string;
  emotion_curve?: string[];
  color_script?: string[];
  anti_ppt_rules?: string[];
  asset_gap_notes?: string[];
}

defineProps<{
  treatment: DirectorTreatmentData | null;
}>();

const expanded = ref(true);
</script>

<template>
  <section v-if="treatment" class="treatment-box">
    <div class="t-head" @click="expanded = !expanded">
      <div class="t-title">
        <span>🎬 导演阐述（Director's Treatment）</span>
        <span class="t-tag">电影工业流程</span>
      </div>
      <span class="t-toggle">{{ expanded ? "收起 ▴" : "展开 ▾" }}</span>
    </div>

    <div v-if="expanded" class="t-body">
      <p v-if="treatment.logline" class="t-logline">{{ treatment.logline }}</p>

      <div class="t-grid">
        <div v-if="treatment.visual_motif" class="t-item">
          <strong>主视觉母题</strong>
          <span>{{ treatment.visual_motif }}</span>
        </div>
        <div v-if="treatment.color_script?.length" class="t-item">
          <strong>色彩流变脚本</strong>
          <span>{{ treatment.color_script.join(" · ") }}</span>
        </div>
      </div>

      <div v-if="treatment.emotion_curve?.length" class="t-curve">
        <strong>情绪张力曲线：</strong>
        <span v-for="(step, i) in treatment.emotion_curve" :key="i" class="curve-chip">{{ step }}</span>
      </div>

      <div v-if="treatment.asset_gap_notes?.length" class="t-gap">
        <strong>⚠ 素材缺口诊断：</strong>{{ treatment.asset_gap_notes.join("；") }}
      </div>
    </div>
  </section>
</template>

<style scoped>
.treatment-box { margin-bottom: 10px; border-radius: var(--radius-md); border: 1px solid rgba(168, 85, 247, 0.35); background: rgba(168, 85, 247, 0.08); overflow: hidden; }
.t-head { display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; cursor: pointer; font-size: 12px; font-weight: 700; color: #e9d5ff; }
.t-title { display: flex; align-items: center; gap: 8px; }
.t-tag { font-size: 10px; padding: 1px 7px; border-radius: 999px; background: rgba(168, 85, 247, 0.22); color: #d8b4fe; }
.t-toggle { font-size: 11px; color: var(--text-muted); }
.t-body { padding: 0 12px 10px; display: flex; flex-direction: column; gap: 7px; font-size: 11.5px; color: var(--text-secondary); }
.t-logline { margin: 0; color: var(--text-primary); font-weight: 600; line-height: 1.45; }
.t-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.t-item { background: rgba(15, 23, 42, 0.5); padding: 6px 9px; border-radius: 6px; border: 1px solid var(--border-subtle); display: flex; flex-direction: column; gap: 2px; }
.t-item strong { font-size: 10.5px; color: var(--accent); }
.t-curve { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.curve-chip { font-size: 10.5px; padding: 2px 7px; border-radius: 999px; background: rgba(56, 189, 248, 0.14); color: #bae6fd; }
.t-gap { padding: 5px 8px; border-radius: 6px; background: rgba(245, 158, 11, 0.12); color: #fde68a; font-size: 11px; }
</style>
