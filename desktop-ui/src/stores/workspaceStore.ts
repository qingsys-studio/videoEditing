/**
 * 单一响应式工作区状态源（WorkspaceStore）：
 * 维护 activeRunId 与 currentRev，任何晚于当前版本的 SSE / 2s 轮询 / 异步 HTTP 快照直接丢弃；
 * 对话流式交互由 chatStore 模块负责。
 */

import { ref } from "vue";
import {
  studioApi,
  type EditBlueprint,
  type HealthInfo,
  type PipelineStateSummary,
  type SkillsPayload,
  type WorkspaceSnapshot,
} from "../services/apiClient";
import { subscribeStudioEvents } from "../services/sseClient";
import { createChatStore } from "./chatStore";

export interface LiveProgress {
  message?: string;
  sub_current?: number;
  sub_total?: number;
}

export interface LogEntry {
  timestamp?: string;
  level: string;
  message: string;
}

const health = ref<HealthInfo | null>(null);
const workspace = ref<WorkspaceSnapshot | null>(null);
const skills = ref<SkillsPayload | null>(null);
const busy = ref(false);
const toastText = ref("");
const liveProgress = ref<LiveProgress | null>(null);
const recentLogs = ref<LogEntry[]>([]);

const activeRunId = ref<string>("");
const currentRev = ref<number>(0);

let eventSource: EventSource | null = null;
let pollTimer: ReturnType<typeof setInterval> | null = null;
let initialized = false;

function showToast(msg: string) {
  toastText.value = msg;
  setTimeout(() => {
    if (toastText.value === msg) toastText.value = "";
  }, 3500);
}

function isStaleUpdate(incomingRunId: string | undefined, incomingRev: number | undefined): boolean {
  const rid = (incomingRunId || "").trim();
  const rev = Number(incomingRev || 0);
  return Boolean(rid && activeRunId.value && rid === activeRunId.value && rev > 0 && rev < currentRev.value);
}

function recordVersion(incomingRunId: string | undefined, incomingRev: number | undefined) {
  const rid = (incomingRunId || "").trim();
  const rev = Number(incomingRev || 0);
  if (rid && rid !== activeRunId.value) {
    activeRunId.value = rid;
    currentRev.value = rev;
    return;
  }
  if (rev > currentRev.value) {
    currentRev.value = rev;
  }
}

function applyWorkspaceSnapshot(fresh: WorkspaceSnapshot, options: { keepLocalChat?: boolean; force?: boolean } = {}) {
  const incomingRunId = fresh.run_id || fresh.pipeline_state?.run_id || "";
  const incomingRev = fresh.state_rev ?? fresh.pipeline_state?.state_rev ?? 0;

  if (!options.force && isStaleUpdate(incomingRunId, incomingRev)) {
    return;
  }
  recordVersion(incomingRunId, incomingRev);

  if ((options.keepLocalChat || chatStore.chatSending.value) && workspace.value && fresh.workspace_root === workspace.value.workspace_root) {
    workspace.value = { ...fresh, chat_history: workspace.value.chat_history };
  } else {
    workspace.value = fresh;
  }
  if (fresh.live_progress) liveProgress.value = fresh.live_progress;
  if (fresh.recent_logs?.length) recentLogs.value = fresh.recent_logs;
}

const chatStore = createChatStore({ workspace, showToast, applyWorkspaceSnapshot });

function applyPipelineState(st: PipelineStateSummary) {
  if (!workspace.value || isStaleUpdate(st.run_id, st.state_rev)) return;
  recordVersion(st.run_id, st.state_rev);
  workspace.value = {
    ...workspace.value,
    run_id: st.run_id || workspace.value.run_id,
    state_rev: st.state_rev ?? workspace.value.state_rev,
    pipeline_state: st,
    pipeline_running: st.status === "RUNNING",
  };
}

async function refreshAll() {
  try {
    const [h, ws, sk] = await Promise.all([
      studioApi.getHealth(),
      studioApi.getWorkspace(),
      studioApi.getSkills(),
    ]);
    health.value = h;
    applyWorkspaceSnapshot(ws, { force: true });
    skills.value = sk;
  } catch (err) {
    showToast(`连接本地引擎失败：${(err as Error).message}`);
  }
}

async function openOrUpdateWorkspace(payload: Record<string, unknown>, toastMsg = "工作空间配置已同步") {
  busy.value = true;
  try {
    const ws = await studioApi.openWorkspace(payload);
    applyWorkspaceSnapshot(ws, { force: true });
    if (toastMsg) showToast(toastMsg);
  } catch (err) {
    showToast(`工作空间更新失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function saveBlueprint(bp: EditBlueprint) {
  busy.value = true;
  try {
    await studioApi.saveBlueprint(bp);
    const ws = await studioApi.getWorkspace();
    applyWorkspaceSnapshot(ws, { keepLocalChat: true, force: true });
    showToast("分镜蓝图微调已保存");
  } catch (err) {
    showToast(`保存蓝图失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function approveRender(bp?: EditBlueprint) {
  busy.value = true;
  try {
    if (bp) await studioApi.saveBlueprint(bp);
    await studioApi.approvePipeline("Approved from Director UI");
    showToast("已放行审批，后台正在渲染成片...");
  } catch (err) {
    showToast(`放行失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function runPipeline() {
  try {
    await studioApi.runPipeline("stage2_blueprint");
    showToast("已创建新 Run 并启动流水线至 Stage 2 分镜审批");
  } catch (err) {
    showToast(`启动失败：${(err as Error).message}`);
  }
}

async function resumePipeline() {
  try {
    await studioApi.resumePipeline();
    showToast("已触发断点续跑");
  } catch (err) {
    showToast(`恢复失败：${(err as Error).message}`);
  }
}

async function cancelPipeline() {
  try {
    await studioApi.cancelPipeline();
    const ws = await studioApi.getWorkspace();
    applyWorkspaceSnapshot(ws, { keepLocalChat: true, force: true });
    liveProgress.value = null;
    showToast("已终止当前流水线运行");
  } catch (err) {
    showToast(`终止失败：${(err as Error).message}`);
  }
}

async function rerenderShot(shotId: string) {
  try {
    await studioApi.rerenderShot(shotId);
    showToast(`正在重渲单镜 ${shotId} 并快速重封装成片...`);
  } catch (err) {
    showToast(`单镜重渲失败：${(err as Error).message}`);
  }
}

async function createFxStyle(payload: Record<string, unknown>) {
  busy.value = true;
  try {
    const res = await studioApi.saveCustomFxStyle(payload);
    skills.value = await studioApi.getSkills();
    showToast(`已保存自定义 FX 风格：${res.fx_style.display_name}`);
  } catch (err) {
    showToast(`保存自定义风格失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function refreshSkills(msg?: string) {
  skills.value = await studioApi.getSkills().catch(() => skills.value);
  if (msg) showToast(msg);
}

function setHealth(h: HealthInfo) {
  health.value = h;
}

function startRealtimeSync() {
  if (initialized) return;
  initialized = true;
  refreshAll();

  eventSource = subscribeStudioEvents({
    onPipelineState: (st) => applyPipelineState(st),
    onStageProgress: (prog) => {
      liveProgress.value = prog;
    },
    onWorkspaceUpdated: (meta) => {
      if (isStaleUpdate(meta.run_id, meta.state_rev)) return;
      studioApi.getWorkspace().then((ws) => applyWorkspaceSnapshot(ws, { keepLocalChat: true })).catch(() => {});
    },
    onSkillsUpdated: () => {
      studioApi.getSkills().then((sk) => (skills.value = sk)).catch(() => {});
    },
    onLog: (log) => {
      recentLogs.value = [...recentLogs.value.slice(-59), log];
      if (log.level === "error") showToast(log.message);
    },
  });

  pollTimer = setInterval(() => {
    const running = workspace.value?.pipeline_running || workspace.value?.pipeline_state?.status === "RUNNING";
    if (running) {
      studioApi.getWorkspace().then((ws) => applyWorkspaceSnapshot(ws, { keepLocalChat: true })).catch(() => {});
    }
  }, 2000);
}

function stopRealtimeSync() {
  eventSource?.close();
  eventSource = null;
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
  initialized = false;
}

export function useWorkspaceStore() {
  return {
    health,
    workspace,
    skills,
    busy,
    toastText,
    liveProgress,
    recentLogs,
    activeRunId,
    currentRev,
    showToast,
    applyWorkspaceSnapshot,
    refreshAll,
    openOrUpdateWorkspace,
    ...chatStore,
    saveBlueprint,
    approveRender,
    runPipeline,
    resumePipeline,
    cancelPipeline,
    rerenderShot,
    createFxStyle,
    refreshSkills,
    setHealth,
    startRealtimeSync,
    stopRealtimeSync,
  };
}
