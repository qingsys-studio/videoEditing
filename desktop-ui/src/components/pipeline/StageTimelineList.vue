<script setup lang="ts">
import type { PipelineStateSummary } from "../../api/studio";

defineProps<{
  stages: PipelineStateSummary["stages"];
  elapsedSec: number;
  recentLogs?: Array<{ timestamp?: string; level: string; message: string }>;
}>();
</script>

<template>
  <div class="stages-list">
    <div v-for="st in stages" :key="st.name" class="stage-item">
      <span v-if="st.status === 'RUNNING'" class="spinner sm" />
      <span v-else class="dot" :class="st.status.toLowerCase()" />
      <div class="stage-body">
        <div class="stage-top">
          <span class="stage-name">{{ st.name }}</span>
          <span v-if="st.status === 'RUNNING'" class="stage-dur accent">{{ elapsedSec.toFixed(1) }}s</span>
          <span v-else-if="st.duration_ms !== null" class="stage-dur">{{ st.duration_ms }}ms</span>
        </div>
        <div v-if="st.summary" class="stage-sum">{{ st.summary }}</div>
      </div>
    </div>
  </div>

  <details v-if="recentLogs?.length" class="logs-drawer">
    <summary>实时执行日志 ({{ recentLogs.length }})</summary>
    <div class="logs-list">
      <div v-for="(lg, idx) in recentLogs" :key="idx" class="log-line" :class="lg.level">
        <span class="log-ts">{{ (lg.timestamp || "").slice(11, 19) }}</span>
        <span>{{ lg.message }}</span>
      </div>
    </div>
  </details>
</template>

<style scoped>
.stages-list { display: flex; flex-direction: column; gap: 8px; }
.stage-item { display: flex; align-items: flex-start; gap: 8px; }
.spinner.sm { width: 9px; height: 9px; margin-top: 3px; border-radius: 50%; border: 2px solid rgba(56, 189, 248, 0.25); border-top-color: var(--accent); animation: spin 0.8s linear infinite; display: inline-block; flex-shrink: 0; }
@keyframes spin { to { transform: rotate(360deg); } }
.dot { width: 8px; height: 8px; border-radius: 50%; margin-top: 4px; flex-shrink: 0; background: var(--text-muted); }
.dot.completed { background: var(--success); }
.dot.failed { background: var(--danger); }
.dot.running { background: var(--accent); }
.dot.skipped { background: #64748b; }
.stage-body { flex: 1; min-width: 0; }
.stage-top { display: flex; justify-content: space-between; font-size: 11px; }
.stage-name { font-family: var(--font-mono); color: var(--text-primary); }
.stage-dur { font-family: var(--font-mono); color: var(--text-muted); }
.stage-dur.accent { color: var(--accent); }
.stage-sum { font-size: 11px; color: var(--text-secondary); margin-top: 2px; line-height: 1.35; }
.logs-drawer { margin-top: 6px; border-top: 1px solid var(--border-subtle); padding-top: 8px; }
.logs-drawer summary { font-size: 11px; color: var(--text-secondary); cursor: pointer; }
.logs-list { margin-top: 6px; max-height: 150px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; font-family: var(--font-mono); font-size: 10px; }
.log-line { display: flex; gap: 6px; color: var(--text-secondary); line-height: 1.35; }
.log-line.error { color: #fca5a5; }
.log-line.warn { color: #fde68a; }
.log-ts { color: var(--text-muted); flex-shrink: 0; }
</style>
