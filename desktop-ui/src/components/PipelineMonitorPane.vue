<script setup lang="ts">
import { computed } from "vue";
import {
  isDesktopWebView,
  postNativeMessage,
  resolveApiUrl,
  type FinalArtifactInfo,
  type PipelineStateSummary,
} from "../api/studio";

const desktopMode = computed(() => isDesktopWebView());

function locateArtifact(path: string) {
  postNativeMessage({ type: "open_in_explorer", path });
}

const props = defineProps<{
  pipelineState: PipelineStateSummary | null;
  finalArtifact: FinalArtifactInfo | null;
  pipelineRunning: boolean;
  workspaceOpened: boolean;
}>();

const emit = defineEmits<{
  (e: "run"): void;
  (e: "approve"): void;
  (e: "resume"): void;
}>();

const statusTone = computed(() => {
  const st = props.pipelineState?.status || "IDLE";
  if (st === "COMPLETED") return "success";
  if (st === "FAILED") return "danger";
  if (st === "WAITING_APPROVAL") return "warning";
  if (st === "RUNNING" || props.pipelineRunning) return "accent";
  return "muted";
});

function formatBytes(n: number): string {
  if (!n) return "0 B";
  const mb = n / (1024 * 1024);
  return mb >= 1 ? `${mb.toFixed(1)} MB` : `${(n / 1024).toFixed(0)} KB`;
}
</script>

<template>
  <aside class="monitor-pane">
    <!-- 成片播放器 -->
    <section class="panel-card player-card">
      <div class="card-header">
        <span class="card-title">成片预览与终片质检</span>
        <span
          v-if="finalArtifact"
          class="gate-badge"
          :class="finalArtifact.gate_verdict === 'PASS' ? 'pass' : 'warn'"
        >
          GATE: {{ finalArtifact.gate_verdict }}
        </span>
      </div>

      <div v-if="finalArtifact" class="player-wrap">
        <video :src="resolveApiUrl(finalArtifact.stream_url)" controls playsinline class="video-el" />
        <div class="artifact-meta">
          <div class="artifact-row">
            <div class="artifact-name">{{ finalArtifact.filename }} ({{ formatBytes(finalArtifact.size_bytes) }})</div>
            <button
              v-if="desktopMode"
              type="button"
              class="btn-locate"
              @click="locateArtifact(finalArtifact.path)"
            >
              打开输出目录
            </button>
          </div>
          <div class="artifact-path" :title="finalArtifact.path">{{ finalArtifact.path }}</div>
        </div>
      </div>
      <div v-else class="player-empty">
        渲染完成后，高清成片将在此处以本地 Range 流式加载并展示 FINAL_ARTIFACT_GATE 质检徽章。
      </div>
    </section>

    <!-- 状态机实时进度 -->
    <section class="panel-card stages-card">
      <div class="card-header">
        <span class="card-title">流水线状态机</span>
        <span class="status-pill" :class="statusTone">
          {{ pipelineRunning ? "RUNNING" : pipelineState?.status || "IDLE" }}
        </span>
      </div>

      <div v-if="pipelineState" class="progress-bar-wrap">
        <div class="progress-track">
          <div class="progress-fill" :style="{ width: `${pipelineState.progress.percent}%` }" />
        </div>
        <span class="progress-label">
          {{ pipelineState.progress.completed }}/{{ pipelineState.progress.total }} ({{ pipelineState.progress.percent }}%)
        </span>
      </div>

      <div class="action-bar">
        <button class="btn-sm" :disabled="!workspaceOpened || pipelineRunning" @click="emit('run')">
          从头运行
        </button>
        <button
          v-if="pipelineState?.status === 'WAITING_APPROVAL'"
          class="btn-sm approve"
          :disabled="pipelineRunning"
          @click="emit('approve')"
        >
          放行审批
        </button>
        <button
          v-if="pipelineState?.status === 'FAILED'"
          class="btn-sm warn"
          :disabled="pipelineRunning"
          @click="emit('resume')"
        >
          断点恢复
        </button>
      </div>

      <div v-if="pipelineState?.last_error" class="error-box">
        [{{ pipelineState.last_error.stage }}] {{ pipelineState.last_error.message }}
      </div>

      <div class="stages-list">
        <div v-for="st in pipelineState?.stages || []" :key="st.name" class="stage-item">
          <span class="dot" :class="st.status.toLowerCase()" />
          <div class="stage-body">
            <div class="stage-top">
              <span class="stage-name">{{ st.name }}</span>
              <span v-if="st.duration_ms !== null" class="stage-dur">{{ st.duration_ms }}ms</span>
            </div>
            <div v-if="st.summary" class="stage-sum">{{ st.summary }}</div>
          </div>
        </div>
      </div>
    </section>
  </aside>
</template>

<style scoped>
.monitor-pane {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px;
  height: 100%;
  overflow-y: auto;
  background: var(--bg-panel);
  border-left: 1px solid var(--border-subtle);
}

.panel-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.gate-badge {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
}

.gate-badge.pass {
  background: rgba(16, 185, 129, 0.2);
  color: var(--success);
  border: 1px solid rgba(16, 185, 129, 0.4);
}

.gate-badge.warn {
  background: rgba(245, 158, 11, 0.2);
  color: var(--warning);
}

.video-el {
  width: 100%;
  max-height: 240px;
  border-radius: var(--radius-sm);
  background: #000;
}

.artifact-meta {
  margin-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.artifact-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.btn-locate {
  padding: 3px 8px;
  border-radius: 4px;
  border: 1px solid var(--border-strong);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 11px;
  font-weight: 600;
  flex-shrink: 0;
}

.artifact-name {
  font-size: 12px;
  font-weight: 600;
}

.artifact-path {
  font-size: 10px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.player-empty {
  padding: 20px 12px;
  text-align: center;
  font-size: 12px;
  color: var(--text-muted);
  border: 1px dashed var(--border-subtle);
  border-radius: var(--radius-sm);
  line-height: 1.5;
}

.status-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.status-pill.success {
  color: var(--success);
  background: rgba(16, 185, 129, 0.16);
}
.status-pill.danger {
  color: var(--danger);
  background: rgba(239, 68, 68, 0.16);
}
.status-pill.warning {
  color: var(--warning);
  background: rgba(245, 158, 11, 0.16);
}
.status-pill.accent {
  color: var(--accent);
  background: var(--accent-soft);
}
.status-pill.muted {
  color: var(--text-muted);
  background: rgba(148, 163, 184, 0.12);
}

.progress-bar-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
}

.progress-track {
  flex: 1;
  height: 6px;
  background: var(--bg-input);
  border-radius: 999px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--accent), var(--success));
  transition: width 0.25s ease;
}

.progress-label {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--text-secondary);
}

.action-bar {
  display: flex;
  gap: 8px;
}

.btn-sm {
  flex: 1;
  padding: 6px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 11px;
  font-weight: 600;
}

.btn-sm.approve {
  background: rgba(16, 185, 129, 0.2);
  border-color: rgba(16, 185, 129, 0.45);
  color: var(--success);
}

.btn-sm.warn {
  background: rgba(245, 158, 11, 0.2);
  border-color: rgba(245, 158, 11, 0.45);
  color: var(--warning);
}

.btn-sm:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.error-box {
  font-size: 11px;
  color: #fecaca;
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid rgba(239, 68, 68, 0.35);
  border-radius: var(--radius-sm);
  padding: 8px;
  line-height: 1.4;
}

.stages-card {
  flex: 1;
}

.stages-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.stage-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-top: 4px;
  flex-shrink: 0;
  background: var(--text-muted);
}

.dot.completed {
  background: var(--success);
}
.dot.failed {
  background: var(--danger);
}
.dot.running {
  background: var(--accent);
}
.dot.skipped {
  background: #64748b;
}

.stage-body {
  flex: 1;
  min-width: 0;
}

.stage-top {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
}

.stage-name {
  font-family: var(--font-mono);
  color: var(--text-primary);
}

.stage-dur {
  font-family: var(--font-mono);
  color: var(--text-muted);
}

.stage-sum {
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
  line-height: 1.35;
}
</style>
