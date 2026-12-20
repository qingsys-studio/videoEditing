<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";
import type { HealthInfo, WorkspaceSnapshot } from "./services/apiClient";
import { useWorkspaceStore } from "./stores/workspaceStore";
import { useI18n } from "./i18n";
import WorkspaceSidebar from "./components/WorkspaceSidebar.vue";
import DirectorChatPane from "./components/DirectorChatPane.vue";
import PipelineMonitorPane from "./components/PipelineMonitorPane.vue";
import SkillDrawerModal from "./components/SkillDrawerModal.vue";
import SettingsModal from "./components/SettingsModal.vue";
import CreativeAssetModal from "./components/assets/CreativeAssetModal.vue";
import GuideModal from "./components/GuideModal.vue";
import { resolveApiUrl } from "./api/studio";

const store = useWorkspaceStore();
const { health, workspace, skills, busy, chatSending, toastText, liveProgress, recentLogs } = store;
const { locale, dict, setLocale, toggleLocale } = useI18n();

watch(
  () => (health.value as (HealthInfo & { ui_locale?: string }) | null)?.ui_locale,
  (loc) => {
    if (loc === "en-US" || loc === "zh-CN") {
      setLocale(loc, false);
    }
  }
);

const showSkillDrawer = ref(false);
const showSettingsModal = ref(false);
const showAssetCenter = ref(false);
const showGuideModal = ref(false);
const assetInitialTab = ref<"blocks" | "subtitles" | "audio" | "fx" | "narrative" | "vault">("blocks");

const effortZhMap: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
  auto: "自动",
};

function formatSettingsBadge(h: HealthInfo | null): string {
  if (!h?.llm_configured) return `⚙ ${dict.value.topbar.settingsPending}`;
  if (h.enable_thinking) {
    const lv = effortZhMap[String(h.reasoning_effort || "medium").toLowerCase()] || "中";
    return `⚙ ${h.llm_model} (${locale.value === "en-US" ? "Think" : "思考"}:${lv})`;
  }
  return `⚙ ${h.llm_model}`;
}

function openAssetsTab(tab: "blocks" | "subtitles" | "audio" | "fx" | "narrative" | "vault" = "blocks") {
  assetInitialTab.value = tab;
  showAssetCenter.value = true;
}

async function handleQuickCreateProject(initialPrompt?: string) {
  try {
    const res = await fetch(resolveApiUrl("/api/workspace/quick-create"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
    store.applyWorkspaceSnapshot(data, { force: true });
    store.showToast("已为你创建新项目，直接开始对话或拖入素材吧！");
    if (initialPrompt && initialPrompt.trim()) {
      await store.sendChat(initialPrompt.trim());
    }
  } catch (err) {
    store.showToast(`新建项目失败：${(err as Error).message}`);
  }
}

async function handleSelectNarrative(styleId: string) {
  if (!workspace.value?.workspace_root) return;
  await store.openOrUpdateWorkspace({ workspace_root: workspace.value.workspace_root, style_id: styleId });
}

async function handleSelectFxStyles(fxStyles: string[]) {
  if (!workspace.value?.workspace_root) return;
  await store.openOrUpdateWorkspace({ workspace_root: workspace.value.workspace_root, fx_styles: fxStyles });
}

function handleSettingsSaved(newHealth: HealthInfo) {
  store.setHealth(newHealth);
  store.showToast(newHealth.llm_configured ? `模型配置已生效 (${newHealth.llm_model})` : "语音与模型配置已保存");
}

function handleWorkspaceRefreshed(ws: WorkspaceSnapshot, msg?: string) {
  store.applyWorkspaceSnapshot(ws, { force: true });
  if (msg) store.showToast(msg);
}

async function handleApplyAssetPatch(patch: Record<string, unknown>, msg: string) {
  if (!workspace.value?.workspace_root) return;
  await store.openOrUpdateWorkspace({ workspace_root: workspace.value.workspace_root, ...patch }, msg);
}

onMounted(() => store.startRealtimeSync());
onUnmounted(() => store.stopRealtimeSync());
</script>

<template>
  <div class="studio-shell">
    <header class="topbar">
      <div class="brand">
        <span class="proj-pill" :class="{ active: Boolean(workspace?.opened) }">
          {{
            workspace?.opened
              ? `${dict.topbar.projectActive} · ${workspace.brief?.production_id || dict.topbar.projectReady}`
              : dict.topbar.welcomeCreate
          }}
        </span>
        <span class="version-tag">v{{ health?.version || "0.6.6" }}</span>
      </div>

      <div class="health-pills">
        <button
          type="button"
          class="pill pill-btn"
          :title="dict.topbar.langToggleTitle"
          @click="toggleLocale"
        >
          🌐 {{ locale === "zh-CN" ? "EN" : "中文" }}
        </button>
        <button type="button" class="pill pill-btn" @click="showGuideModal = true">
          ❓ {{ dict.topbar.guide }}
        </button>
        <button type="button" class="pill pill-btn accent-pill" @click="openAssetsTab('blocks')">
          📦 {{ dict.topbar.assets }}
        </button>
        <button
          type="button"
          class="pill pill-btn"
          :class="{ ok: health?.llm_configured, warn: !health?.llm_configured }"
          :title="dict.topbar.settingsTitle"
          @click="showSettingsModal = true"
        >
          {{ formatSettingsBadge(health) }}
        </button>
      </div>
    </header>

    <div class="workspace-grid">
      <WorkspaceSidebar
        :workspace="workspace"
        :skills="skills"
        :loading="busy"
        @apply-workspace="store.openOrUpdateWorkspace"
        @quick-create="handleQuickCreateProject()"
        @open-skills="openAssetsTab($event || 'blocks')"
        @workspace-refreshed="handleWorkspaceRefreshed"
      />

      <DirectorChatPane
        :messages="workspace?.chat_history || []"
        :active-blueprint="workspace?.blueprint || null"
        :fx-styles="skills?.fx_styles || []"
        :media-assets="workspace?.media_assets || []"
        :awaiting-approval="workspace?.pipeline_state?.status === 'WAITING_APPROVAL'"
        :has-rendered-output="Boolean(workspace?.final_artifact)"
        :sending="chatSending"
        :workspace-opened="Boolean(workspace?.opened)"
        :llm-configured="Boolean(health?.llm_configured)"
        @send="store.sendChat"
        @quick-start="handleQuickCreateProject"
        @open-settings="showSettingsModal = true"
        @open-assets="openAssetsTab('blocks')"
        @stop-stream="store.stopChatStream"
        @clear-chat="store.clearChat"
        @confirm-proposal="store.confirmProposal"
        @reject-proposal="store.rejectProposal"
        @edit-resend="store.editAndResendMessage"
        @save-blueprint="store.saveBlueprint"
        @approve-render="store.approveRender"
        @rerender-shot="store.rerenderShot"
      />

      <PipelineMonitorPane
        :pipeline-state="workspace?.pipeline_state || null"
        :final-artifact="workspace?.final_artifact || null"
        :blueprint="workspace?.blueprint || null"
        :pipeline-running="Boolean(workspace?.pipeline_running)"
        :workspace-opened="Boolean(workspace?.opened)"
        :live-progress="liveProgress"
        :recent-logs="recentLogs"
        @run="store.runPipeline"
        @approve="store.approveRender()"
        @resume="store.resumePipeline"
        @cancel="store.cancelPipeline"
        @rerender-shot="store.rerenderShot"
        @refined="(msg: string) => { store.refreshAll(); store.showToast(msg); }"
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
      @create-fx="store.createFxStyle"
      @skills-changed="store.refreshSkills"
    />

    <SettingsModal
      :visible="showSettingsModal"
      @close="showSettingsModal = false"
      @saved="handleSettingsSaved"
    />

    <CreativeAssetModal
      :visible="showAssetCenter"
      :initial-tab="assetInitialTab"
      :workspace-opened="Boolean(workspace?.opened)"
      :skills="skills"
      :active-paradigms="
        Array.isArray(workspace?.brief?.editing?.preferred_paradigms)
          ? workspace.brief.editing.preferred_paradigms
          : []
      "
      :active-three-vault-refs="
        Array.isArray(workspace?.brief?.editing?.three_vault_refs)
          ? workspace.brief.editing.three_vault_refs
          : []
      "
      :active-voice-mode="workspace?.brief?.audio?.voice_mode || 'tts'"
      :active-burn-subtitles="workspace?.brief?.delivery?.burn_subtitles !== false"
      :active-subtitle-style="workspace?.brief?.delivery?.subtitle_style || 'auto'"
      :active-subtitle-font-size="Number(workspace?.brief?.delivery?.subtitle_font_size || 48)"
      :active-subtitle-effect="String(workspace?.brief?.delivery?.subtitle_effect || 'auto')"
      :active-bgm-track-id="workspace?.brief?.audio?.bgm_track_id || ''"
      :active-bgm-path="workspace?.brief?.audio?.bgm_path || ''"
      :active-bgm-disabled="Boolean(workspace?.brief?.audio?.bgm_disabled)"
      :active-voice-path="workspace?.brief?.assets?.voice?.path || ''"
      :active-narrative-id="workspace?.brief?.editing?.skill || 'product-launch-kinetic'"
      :active-fx-styles="
        Array.isArray(workspace?.brief?.editing?.fx_styles)
          ? workspace.brief.editing.fx_styles
          : [workspace?.brief?.editing?.fx_style || 'auto']
      "
      @close="showAssetCenter = false"
      @apply-workspace="handleApplyAssetPatch"
      @select-narrative="handleSelectNarrative"
      @select-fx-styles="handleSelectFxStyles"
      @create-fx="store.createFxStyle"
      @skills-changed="store.refreshSkills"
    />

    <GuideModal :visible="showGuideModal" @close="showGuideModal = false" />
    <div v-if="toastText" class="toast">{{ toastText }}</div>
  </div>
</template>

<style scoped>
.studio-shell {
  width: 100%;
  height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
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

.brand-logo {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  display: block;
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
  min-width: 0;
  overflow: hidden;
  display: grid;
  grid-template-columns: 310px minmax(0, 1fr) 340px;
  grid-template-rows: minmax(0, 1fr);
}

.workspace-grid > * {
  min-height: 0;
  min-width: 0;
}

.toast {
  position: fixed;
  top: 56px;
  left: 50%;
  transform: translateX(-50%);
  background: rgba(15, 23, 42, 0.94);
  color: var(--text-primary);
  border: 1px solid var(--border-strong);
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 12px;
  box-shadow: 0 10px 32px rgba(0, 0, 0, 0.5);
  z-index: 250;
  pointer-events: none;
}

.proj-pill {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.65);
  border: 1px solid var(--border-subtle);
}

.proj-pill.active {
  color: #e2e8f0;
  border-color: rgba(56, 189, 248, 0.35);
}

.accent-pill {
  border-color: rgba(56, 189, 248, 0.45) !important;
  color: #7dd3fc !important;
}

.pill.warn {
  border-color: rgba(245, 158, 11, 0.45) !important;
  color: #fde68a !important;
}
</style>
