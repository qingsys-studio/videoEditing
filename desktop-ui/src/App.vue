<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import {
  studioApi,
  type EditBlueprint,
  type HealthInfo,
  type SkillsPayload,
  type WorkspaceSnapshot,
} from "./api/studio";
import WorkspaceSidebar from "./components/WorkspaceSidebar.vue";
import DirectorChatPane from "./components/DirectorChatPane.vue";
import PipelineMonitorPane from "./components/PipelineMonitorPane.vue";
import SkillDrawerModal from "./components/SkillDrawerModal.vue";
import SettingsModal from "./components/SettingsModal.vue";

const health = ref<HealthInfo | null>(null);
const workspace = ref<WorkspaceSnapshot | null>(null);
const skills = ref<SkillsPayload | null>(null);
const showSkillDrawer = ref(false);
const showSettingsModal = ref(false);
const busy = ref(false);
const toastText = ref("");

let eventSource: EventSource | null = null;

const effortZhMap: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
  auto: "自动",
};

function formatLlmBadge(h: HealthInfo | null): string {
  if (!h?.llm_configured) return "LLM 未配置 · 点击设置";
  if (h.enable_thinking) {
    const lv = effortZhMap[String(h.reasoning_effort || "medium").toLowerCase()] || "中";
    return `LLM 已就绪 (${h.llm_model} · 深度思考: ${lv})`;
  }
  return `LLM 已就绪 (${h.llm_model})`;
}

function showToast(msg: string) {
  toastText.value = msg;
  setTimeout(() => {
    if (toastText.value === msg) toastText.value = "";
  }, 3500);
}

async function refreshAll() {
  try {
    const [h, ws, sk] = await Promise.all([
      studioApi.getHealth(),
      studioApi.getWorkspace(),
      studioApi.getSkills(),
    ]);
    health.value = h;
    workspace.value = ws;
    skills.value = sk;
  } catch (err) {
    showToast(`连接本地引擎失败：${(err as Error).message}`);
  }
}

async function handleApplyWorkspace(payload: Record<string, unknown>) {
  busy.value = true;
  try {
    workspace.value = await studioApi.openWorkspace(payload);
    showToast("工作空间配置已同步");
  } catch (err) {
    showToast(`工作空间更新失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function handleSelectNarrative(styleId: string) {
  if (!workspace.value?.workspace_root) return;
  await handleApplyWorkspace({
    workspace_root: workspace.value.workspace_root,
    style_id: styleId,
  });
}

async function handleSelectFxStyles(fxStyles: string[]) {
  if (!workspace.value?.workspace_root) return;
  await handleApplyWorkspace({
    workspace_root: workspace.value.workspace_root,
    fx_styles: fxStyles,
  });
}

async function handleCreateFx(payload: Record<string, unknown>) {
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

async function handleSendChat(text: string) {
  busy.value = true;
  try {
    const res = await studioApi.sendChat(text);
    workspace.value = res.workspace;
  } catch (err) {
    showToast(`对话执行失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function handleSaveBlueprint(bp: EditBlueprint) {
  busy.value = true;
  try {
    await studioApi.saveBlueprint(bp);
    workspace.value = await studioApi.getWorkspace();
    showToast("分镜蓝图微调已保存");
  } catch (err) {
    showToast(`保存蓝图失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function handleApproveRender(bp?: EditBlueprint) {
  busy.value = true;
  try {
    if (bp) {
      await studioApi.saveBlueprint(bp);
    }
    await studioApi.approvePipeline("Approved from Director UI");
    showToast("已放行审批，后台正在渲染成片...");
  } catch (err) {
    showToast(`放行失败：${(err as Error).message}`);
  } finally {
    busy.value = false;
  }
}

async function handleRunPipeline() {
  try {
    await studioApi.runPipeline("stage2_blueprint");
    showToast("已启动流水线至 Stage 2 分镜审批");
  } catch (err) {
    showToast(`启动失败：${(err as Error).message}`);
  }
}

async function handleResumePipeline() {
  try {
    await studioApi.resumePipeline();
    showToast("已触发断点续跑");
  } catch (err) {
    showToast(`恢复失败：${(err as Error).message}`);
  }
}

async function handleRerenderShot(shotId: string) {
  try {
    await studioApi.rerenderShot(shotId);
    showToast(`正在重渲单镜 ${shotId} 并快速重封装成片...`);
  } catch (err) {
    showToast(`单镜重渲失败：${(err as Error).message}`);
  }
}

function handleSettingsSaved(newHealth: HealthInfo) {
  health.value = newHealth;
  showToast(newHealth.llm_configured ? `模型配置已生效 (${newHealth.llm_model})` : "语音与模型配置已保存");
}

async function handleSkillsChanged(msg: string) {
  skills.value = await studioApi.getSkills().catch(() => skills.value);
  showToast(msg);
}

function handleWorkspaceRefreshed(ws: WorkspaceSnapshot, msg?: string) {
  workspace.value = ws;
  if (msg) showToast(msg);
}

onMounted(async () => {
  await refreshAll();
  eventSource = studioApi.subscribeEvents({
    onPipelineState: (st) => {
      if (workspace.value) {
        workspace.value = { ...workspace.value, pipeline_state: st };
      }
    },
    onWorkspaceUpdated: () => {
      studioApi.getWorkspace().then((ws) => (workspace.value = ws)).catch(() => {});
    },
    onSkillsUpdated: () => {
      studioApi.getSkills().then((sk) => (skills.value = sk)).catch(() => {});
    },
    onLog: (log) => {
      if (log.level === "error") showToast(log.message);
    },
  });
});

onUnmounted(() => {
  eventSource?.close();
});
</script>

<template>
  <div class="studio-shell">
    <header class="topbar">
      <div class="brand">
        <span class="brand-dot" />
        <strong>Video Editing Studio</strong>
        <span class="version-tag">{{ health?.version || "offline" }}</span>
      </div>

      <div class="health-pills">
        <span class="pill" :class="{ ok: health?.ffmpeg_ready }">FFmpeg</span>
        <span class="pill" :class="{ ok: health?.motion_studio_ready }">MotionStudio 3D</span>
        <button
          type="button"
          class="pill pill-btn"
          :class="{ ok: health?.llm_configured }"
          title="点击配置大语言模型、深度思考与 TTS 默认音色"
          @click="showSettingsModal = true"
        >
          {{ formatLlmBadge(health) }}
        </button>
        <button type="button" class="pill pill-btn" @click="showSettingsModal = true">
          ⚙ 引擎与模型设置
        </button>
      </div>
    </header>

    <div class="workspace-grid">
      <WorkspaceSidebar
        :workspace="workspace"
        :skills="skills"
        :loading="busy"
        @apply-workspace="handleApplyWorkspace"
        @open-skills="showSkillDrawer = true"
        @workspace-refreshed="handleWorkspaceRefreshed"
      />

      <DirectorChatPane
        :messages="workspace?.chat_history || []"
        :active-blueprint="workspace?.blueprint || null"
        :fx-styles="skills?.fx_styles || []"
        :awaiting-approval="workspace?.pipeline_state?.status === 'WAITING_APPROVAL'"
        :sending="busy"
        :workspace-opened="Boolean(workspace?.opened)"
        @send="handleSendChat"
        @save-blueprint="handleSaveBlueprint"
        @approve-render="handleApproveRender"
        @rerender-shot="handleRerenderShot"
      />

      <PipelineMonitorPane
        :pipeline-state="workspace?.pipeline_state || null"
        :final-artifact="workspace?.final_artifact || null"
        :pipeline-running="Boolean(workspace?.pipeline_running)"
        :workspace-opened="Boolean(workspace?.opened)"
        @run="handleRunPipeline"
        @approve="handleApproveRender()"
        @resume="handleResumePipeline"
      />
    </div>

    <SkillDrawerModal
      :visible="showSkillDrawer"
      :skills="skills"
      :active-narrative-id="workspace?.brief?.editing?.skill || 'product-launch-kinetic'"
      :active-fx-styles="
        Array.isArray(workspace?.brief?.editing?.fx_styles)
          ? workspace.brief.editing.fx_styles
          : [workspace?.brief?.editing?.fx_style || 'auto']
      "
      @close="showSkillDrawer = false"
      @select-narrative="handleSelectNarrative"
      @select-fx-styles="handleSelectFxStyles"
      @create-fx="handleCreateFx"
      @skills-changed="handleSkillsChanged"
    />

    <SettingsModal
      :visible="showSettingsModal"
      @close="showSettingsModal = false"
      @saved="handleSettingsSaved"
    />

    <div v-if="toastText" class="toast">{{ toastText }}</div>
  </div>
</template>

<style scoped>
.studio-shell {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.topbar {
  height: 46px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--bg-panel);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.brand {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
}

.brand-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--accent);
  box-shadow: 0 0 12px var(--accent);
}

.version-tag {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--text-muted);
}

.health-pills {
  display: flex;
  gap: 8px;
}

.pill {
  font-size: 11px;
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.1);
  color: var(--text-muted);
  border: 1px solid var(--border-subtle);
}

.pill.ok {
  color: var(--success);
  background: rgba(16, 185, 129, 0.14);
  border-color: rgba(16, 185, 129, 0.35);
}

.pill-btn {
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s;
}

.pill-btn:hover {
  border-color: var(--border-strong);
  color: var(--text-primary);
}

.workspace-grid {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 310px minmax(0, 1fr) 340px;
}

.toast {
  position: fixed;
  bottom: 20px;
  left: 50%;
  transform: translateX(-50%);
  background: #1e293b;
  color: var(--text-primary);
  border: 1px solid var(--border-strong);
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 12px;
  box-shadow: 0 10px 32px rgba(0, 0, 0, 0.5);
  z-index: 200;
}
</style>
