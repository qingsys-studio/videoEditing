<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import {
  isDesktopWebView,
  postNativeMessage,
  resolveApiUrl,
  type FinalArtifactInfo,
  type PipelineStateSummary,
} from "../api/studio";
import StageTimelineList from "./pipeline/StageTimelineList.vue";
import ShotTimelineBar from "./cinema/ShotTimelineBar.vue";
import StageLivePreview from "./cinema/StageLivePreview.vue";
import { useI18n } from "../i18n";

const { dict } = useI18n();

const props = defineProps<{
  pipelineState: PipelineStateSummary | null;
  finalArtifact: FinalArtifactInfo | null;
  blueprint?: Record<string, unknown> | null;
  pipelineRunning: boolean;
  workspaceOpened: boolean;
  liveProgress?: { message?: string; sub_current?: number; sub_total?: number } | null;
  recentLogs?: Array<{ timestamp?: string; level: string; message: string }>;
}>();

const emit = defineEmits<{
  (e: "run"): void;
  (e: "approve"): void;
  (e: "resume"): void;
  (e: "cancel"): void;
  (e: "rerender-shot", shotId: string): void;
  (e: "refined", message: string): void;
}>();

const videoEl = ref<HTMLVideoElement | null>(null);
const previewMode = ref<"artifact" | "live">("artifact");
const currentTimeSec = ref(0);
const videoDurationSec = ref(0);

function handleTimeUpdate(ev: Event) {
  const el = ev.target as HTMLVideoElement | null;
  if (el) currentTimeSec.value = el.currentTime || 0;
}

function handleLoadedMetadata(ev: Event) {
  const el = ev.target as HTMLVideoElement | null;
  if (el && Number.isFinite(el.duration)) videoDurationSec.value = el.duration;
}

function seekToSec(sec: number) {
  if (!videoEl.value) return;
  videoEl.value.currentTime = Math.max(0, sec);
  currentTimeSec.value = Math.max(0, sec);
}

const desktopMode = computed(() => isDesktopWebView());
const elapsedSec = ref(0);
let timerId: ReturnType<typeof setInterval> | null = null;

const isActiveRunning = computed(
  () => props.pipelineRunning || props.pipelineState?.status === "RUNNING"
);

watch(
  isActiveRunning,
  (running) => {
    if (running) {
      elapsedSec.value = 0;
      if (timerId) clearInterval(timerId);
      timerId = setInterval(() => {
        elapsedSec.value = Math.round((elapsedSec.value + 0.2) * 10) / 10;
      }, 200);
    } else if (timerId) {
      clearInterval(timerId);
      timerId = null;
    }
  },
  { immediate: true }
);

onUnmounted(() => { if (timerId) clearInterval(timerId); });

function locateArtifact(path: string) {
  postNativeMessage({ type: "open_in_explorer", path });
}

function stripAnsi(s: string): string {
  return (s || "").replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, "");
}

const cleanErrorSummary = computed(() => {
  const err = props.pipelineState?.last_error;
  if (!err) return "";
  const raw = stripAnsi(err.summary || err.message || "");
  return raw.split(/\r?\n/).find((l) => l.trim())?.slice(0, 180) || "执行失败";
});

const cleanErrorDetail = computed(() => {
  const err = props.pipelineState?.last_error;
  if (!err) return "";
  return stripAnsi([err.message, err.traceback].filter(Boolean).join("\n\n"));
});

const smoothPercent = computed(() => {
  const p = props.pipelineState?.progress;
  if (!p || !p.total || p.total <= 0) return 0;
  const completed = Math.max(0, Math.min(p.total, Number(p.completed) || 0));
  let base = (completed / p.total) * 100;
  if (isActiveRunning.value && props.liveProgress?.sub_total && props.liveProgress.sub_total > 0) {
    const subRatio = Math.max(0, Math.min(0.95, (props.liveProgress.sub_current || 0) / props.liveProgress.sub_total));
    base = Math.min(99, base + (subRatio / p.total) * 100);
  }
  return Math.max(0, Math.min(100, Math.round(base * 10) / 10));
});

const statusTone = computed(() => {
  const st = isActiveRunning.value ? "RUNNING" : props.pipelineState?.status || "IDLE";
  if (st === "COMPLETED") return "success";
  if (st === "FAILED") return "danger";
  if (st === "CANCELLED") return "muted";
  if (st === "WAITING_APPROVAL") return "warning";
  if (st === "RUNNING") return "accent";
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
    <section class="panel-card player-card">
      <div class="card-header">
        <span class="card-title">{{ dict.monitor.previewTitle }}</span>
        <div style="display: flex; align-items: center; gap: 6px;">
          <button
            type="button"
            class="btn-locate"
            @click="previewMode = previewMode === 'live' ? 'artifact' : 'live'"
          >
            {{ previewMode === "live" ? "切回成片" : "实时舞台" }}
          </button>
          <span v-if="finalArtifact" class="gate-badge" :class="finalArtifact.gate_verdict === 'PASS' ? 'pass' : 'warn'">
            {{ finalArtifact.gate_verdict === "PASS" ? dict.monitor.gatePass : `QA: ${finalArtifact.gate_verdict}` }}
          </span>
        </div>
      </div>

      <StageLivePreview v-if="previewMode === 'live'" :blueprint="blueprint || null" />
      <div v-else-if="finalArtifact" class="player-wrap">
        <video
          ref="videoEl"
          :src="resolveApiUrl(finalArtifact.stream_url)"
          controls
          playsinline
          class="video-el"
          @timeupdate="handleTimeUpdate"
          @loadedmetadata="handleLoadedMetadata"
        />
        <ShotTimelineBar
          :blueprint="blueprint || null"
          :current-time-sec="currentTimeSec"
          :total-duration-sec="videoDurationSec"
          :disabled="isActiveRunning"
          @seek="seekToSec"
          @rerender-shot="emit('rerender-shot', $event)"
          @refined="emit('refined', $event)"
        />
        <div class="artifact-meta">
          <div class="artifact-row">
            <div class="artifact-name">{{ finalArtifact.filename }} ({{ formatBytes(finalArtifact.size_bytes) }})</div>
            <button v-if="desktopMode" type="button" class="btn-locate" @click="locateArtifact(finalArtifact.path)">
              打开输出目录
            </button>
          </div>
          <div class="artifact-path" :title="finalArtifact.path">{{ finalArtifact.path }}</div>
        </div>
      </div>
      <div v-else class="player-empty">
        {{ dict.monitor.emptyHint }}
      </div>
    </section>

    <section class="panel-card stages-card">
      <div class="card-header">
        <span class="card-title">{{ dict.monitor.progressTitle }}</span>
        <span class="status-pill" :class="statusTone">
          <span v-if="isActiveRunning" class="spinner" />
          {{ isActiveRunning ? `${elapsedSec.toFixed(1)}s` : pipelineState?.status === "COMPLETED" ? dict.monitor.statusCompleted : pipelineState?.status === "WAITING_APPROVAL" ? dict.monitor.statusWaiting : pipelineState?.status || dict.monitor.statusIdle }}
        </span>
      </div>

      <div v-if="pipelineState" class="progress-bar-wrap">
        <div class="progress-track">
          <div class="progress-fill" :class="[statusTone, { animated: isActiveRunning }]" :style="{ width: `${smoothPercent}%` }" />
        </div>
        <span class="progress-label">
          {{ pipelineState.progress.completed }}/{{ pipelineState.progress.total }} ({{ smoothPercent }}%)
        </span>
      </div>

      <div v-if="isActiveRunning && liveProgress?.message" class="heartbeat-bar">
        <span class="spinner sm" />
        <span>{{ liveProgress.message }}</span>
      </div>

      <div class="action-bar">
        <button v-if="isActiveRunning" class="btn-sm danger-solid" @click="emit('cancel')">■ 终止运行</button>
        <template v-else>
          <button class="btn-sm" :disabled="!workspaceOpened" @click="emit('run')">从头运行</button>
          <button v-if="pipelineState?.status === 'WAITING_APPROVAL'" class="btn-sm approve" @click="emit('approve')">放行审批</button>
          <button v-if="pipelineState?.status === 'FAILED' || pipelineState?.status === 'CANCELLED'" class="btn-sm warn" @click="emit('resume')">断点恢复</button>
        </template>
      </div>

      <div v-if="pipelineState?.last_error" class="error-box">
        <div class="error-headline"><strong>[{{ pipelineState.last_error.stage }}]</strong> {{ cleanErrorSummary }}</div>
        <details v-if="cleanErrorDetail" class="error-details">
          <summary>展开技术详情</summary>
          <pre>{{ cleanErrorDetail }}</pre>
        </details>
      </div>

      <StageTimelineList
        :stages="pipelineState?.stages || []"
        :elapsed-sec="elapsedSec"
        :recent-logs="recentLogs"
      />
    </section>
  </aside>
</template>

<style scoped>
.monitor-pane { display: flex; flex-direction: column; gap: 12px; padding: 12px; height: 100%; min-height: 0; min-width: 0; overflow-y: auto; overflow-x: hidden; background: var(--bg-panel); border-left: 1px solid var(--border-subtle); }
.panel-card { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.stages-card { flex: 1; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
.card-title { font-size: 12px; font-weight: 700; color: var(--text-secondary); text-transform: uppercase; letter-spacing: 0.04em; }
.gate-badge { font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; }
.gate-badge.pass { background: rgba(16, 185, 129, 0.2); color: var(--success); border: 1px solid rgba(16, 185, 129, 0.4); }
.gate-badge.warn { background: rgba(245, 158, 11, 0.2); color: var(--warning); }
.video-el { width: 100%; max-height: 240px; border-radius: var(--radius-sm); background: #000; }
.artifact-meta { margin-top: 6px; display: flex; flex-direction: column; gap: 2px; }
.artifact-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.btn-locate { padding: 3px 8px; border-radius: 4px; border: 1px solid var(--border-strong); background: var(--accent-soft); color: var(--accent); font-size: 11px; font-weight: 600; flex-shrink: 0; }
.artifact-name { font-size: 12px; font-weight: 600; }
.artifact-path { font-size: 10px; color: var(--text-muted); font-family: var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.player-empty { padding: 18px 12px; text-align: center; font-size: 12px; color: var(--text-muted); border: 1px dashed var(--border-subtle); border-radius: var(--radius-sm); line-height: 1.5; }
.status-pill { display: inline-flex; align-items: center; gap: 5px; font-size: 10px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }
.status-pill.success { color: var(--success); background: rgba(16, 185, 129, 0.16); }
.status-pill.danger { color: var(--danger); background: rgba(239, 68, 68, 0.16); }
.status-pill.warning { color: var(--warning); background: rgba(245, 158, 11, 0.16); }
.status-pill.accent { color: var(--accent); background: var(--accent-soft); }
.status-pill.muted { color: var(--text-muted); background: rgba(148, 163, 184, 0.12); }
.spinner { width: 10px; height: 10px; border-radius: 50%; border: 2px solid rgba(56, 189, 248, 0.25); border-top-color: var(--accent); animation: spin 0.8s linear infinite; display: inline-block; flex-shrink: 0; }
.spinner.sm { width: 9px; height: 9px; margin-top: 3px; }
@keyframes spin { to { transform: rotate(360deg); } }
.heartbeat-bar { display: flex; align-items: flex-start; gap: 6px; font-size: 11px; color: var(--accent); background: rgba(56, 189, 248, 0.08); border: 1px solid rgba(56, 189, 248, 0.24); border-radius: var(--radius-sm); padding: 6px 8px; line-height: 1.4; }
.progress-bar-wrap { display: flex; align-items: center; gap: 8px; }
.progress-track { flex: 1; min-width: 0; position: relative; height: 7px; background: rgba(148, 163, 184, 0.16); border-radius: 999px; overflow: hidden; }
.progress-fill { height: 100%; border-radius: 999px; transition: width 0.25s ease, background 0.25s ease; background: var(--accent); }
.progress-fill.accent { background: linear-gradient(90deg, #0284c7, #38bdf8, #0284c7); background-size: 200% 100%; }
.progress-fill.accent.animated { animation: progress-shimmer 1.8s linear infinite; }
.progress-fill.success { background: var(--success); }
.progress-fill.danger { background: var(--danger); }
.progress-fill.warning { background: var(--warning); }
.progress-fill.muted { background: rgba(148, 163, 184, 0.55); }
@keyframes progress-shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
.progress-label { flex-shrink: 0; font-size: 11px; font-family: var(--font-mono); color: var(--text-secondary); }
.action-bar { display: flex; gap: 8px; }
.btn-sm { flex: 1; padding: 6px 8px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-primary); font-size: 11px; font-weight: 600; }
.btn-sm.approve { background: rgba(16, 185, 129, 0.2); border-color: rgba(16, 185, 129, 0.45); color: var(--success); }
.btn-sm.warn { background: rgba(245, 158, 11, 0.2); border-color: rgba(245, 158, 11, 0.45); color: var(--warning); }
.btn-sm.danger-solid { background: rgba(239, 68, 68, 0.22); border-color: rgba(239, 68, 68, 0.65); color: #fecaca; }
.btn-sm:disabled { opacity: 0.45; cursor: not-allowed; }
.error-box { font-size: 11px; color: #fecaca; background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.35); border-radius: var(--radius-sm); padding: 8px; line-height: 1.45; }
.error-headline { word-break: break-word; }
.error-details { margin-top: 6px; }
.error-details summary { cursor: pointer; color: #fca5a5; font-size: 10px; }
.error-details pre { margin: 6px 0 0; max-height: 160px; overflow: auto; font-size: 10px; font-family: var(--font-mono); white-space: pre-wrap; word-break: break-all; color: #fee2e2; }
</style>
