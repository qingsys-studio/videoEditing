<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { SkillsPayload } from "../../api/studio";
import { assetLibraryApi, type AssetLibraryPayload } from "../../services/assetLibraryApi";
import FxCreateForm from "../skills/FxCreateForm.vue";
import FxStyleTab from "../skills/FxStyleTab.vue";
import NarrativeStyleTab from "../skills/NarrativeStyleTab.vue";
import AudioLibraryTab from "./AudioLibraryTab.vue";
import AssetFormatGuideModal from "./AssetFormatGuideModal.vue";
import SubtitleStyleTab from "./SubtitleStyleTab.vue";
import ThreeVaultTab from "./ThreeVaultTab.vue";
import VisualBlocksTab from "./VisualBlocksTab.vue";

const props = defineProps<{
  visible: boolean;
  workspaceOpened: boolean;
  skills: SkillsPayload | null;
  initialTab?: "blocks" | "subtitles" | "audio" | "fx" | "narrative" | "vault";
  activeParadigms: string[];
  activeThreeVaultRefs?: string[];
  activeVoiceMode?: string;
  activeBurnSubtitles?: boolean;
  activeSubtitleStyle: string;
  activeSubtitleFontSize?: number;
  activeSubtitleEffect?: string;
  activeBgmTrackId: string;
  activeBgmPath: string;
  activeBgmDisabled: boolean;
  activeVoicePath: string;
  activeTtsVoice?: string;
  activeNarrativeId: string;
  activeFxStyles: string[];
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "apply-workspace", payload: Record<string, unknown>, msg: string): void;
  (e: "select-narrative", styleId: string): void;
  (e: "select-fx-styles", fxStyles: string[]): void;
  (e: "create-fx", payload: Record<string, unknown>): void;
  (e: "skills-changed", message: string): void;
}>();

const activeTab = ref<"blocks" | "subtitles" | "audio" | "fx" | "narrative" | "vault" | "create_fx">("blocks");
const library = ref<AssetLibraryPayload | null>(null);
const banner = ref<{ kind: "ok" | "err"; text: string } | null>(null);
const importInputRef = ref<HTMLInputElement | null>(null);
const importingPkg = ref(false);
const showFormatGuide = ref(false);

async function handleUnifiedImport(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0];
  if (!f) return;
  importingPkg.value = true;
  try {
    const res = await assetLibraryApi.importAsset(f);
    await loadLibrary();
    emit("skills-changed", res.message || `已导入资产：${res.name}`);
    banner.value = { kind: "ok", text: res.message || `已导入资产：${res.name}` };
  } catch (err) {
    banner.value = { kind: "err", text: `导入资产包失败：${(err as Error).message}` };
  } finally {
    importingPkg.value = false;
    (ev.target as HTMLInputElement).value = "";
  }
}

async function handleUnifiedExport(assetType: string, assetId: string) {
  try {
    const res = await assetLibraryApi.exportAsset(assetType, assetId);
    banner.value = { kind: "ok", text: `已导出标准资产包：${res.filename}` };
  } catch (err) {
    banner.value = { kind: "err", text: `导出失败：${(err as Error).message}` };
  }
}

async function loadLibrary() {
  try {
    library.value = await assetLibraryApi.getLibrary();
  } catch (err) {
    banner.value = { kind: "err", text: `加载创作配方库失败：${(err as Error).message}` };
  }
}

watch(
  () => props.visible,
  (v) => {
    if (v) {
      banner.value = null;
      if (props.initialTab) activeTab.value = props.initialTab;
      loadLibrary();
    }
  }
);

const recipeSummary = computed(() => {
  const blocks = props.activeParadigms.length ? props.activeParadigms.join(" + ") : "AI 自动混搭";
  const sub = props.activeBurnSubtitles === false ? "不加字幕" : props.activeSubtitleStyle || "auto";
  const bgm = props.activeBgmDisabled ? "无配乐" : props.activeBgmPath ? "自定义曲目" : props.activeBgmTrackId || "自动匹配";
  const voice = props.activeVoiceMode === "none" ? "不加配音" : props.activeVoicePath ? "真人干声" : props.activeTtsVoice || "云希 (AI)";
  return { blocks, sub, bgm, voice };
});

function handleUpdateVaultRefs(ids: string[]) {
  if (!props.workspaceOpened) {
    banner.value = { kind: "err", text: "请先在左侧打开工作空间后再勾选 3D 参考灵感" };
    return;
  }
  const msg = ids.length ? `已勾选 ${ids.length} 项 3D 灵感参考（AI 将融合借鉴）` : "已切回默认 3D 灵感参考";
  emit("apply-workspace", { three_vault_refs: ids }, msg);
  banner.value = { kind: "ok", text: msg };
}

function handleUpdateParadigms(ids: string[]) {
  if (!props.workspaceOpened) {
    banner.value = { kind: "err", text: "请先在左侧打开工作空间后再保存画面积木配方" };
    return;
  }
  const msg = ids.length ? `已点选画面积木：${ids.join(" + ")}` : "已切换为 AI 自动混搭画面积木";
  emit("apply-workspace", { visual_paradigms: ids }, msg);
  banner.value = { kind: "ok", text: msg };
}

function handleSelectSubtitle(styleId: string) {
  if (!props.workspaceOpened) {
    banner.value = { kind: "err", text: "请先在左侧打开工作空间后再应用字幕风格" };
    return;
  }
  emit("apply-workspace", { subtitle_style: styleId }, `已切换动效字幕皮肤：${styleId}`);
  banner.value = { kind: "ok", text: `已应用动效字幕：${styleId}` };
}

function resetAllToAiAuto() {
  if (!props.workspaceOpened) return;
  emit(
    "apply-workspace",
    { visual_paradigms: [], subtitle_style: "auto", fx_styles: ["auto"], bgm_disabled: false },
    "已切换为全自动配方：交给 AI 导演按内容自主搭配"
  );
  banner.value = { kind: "ok", text: "已切换为「🤖 AI 全权搭配」模式" };
}
</script>

<template>
  <div v-if="visible" class="modal-backdrop" @click.self="emit('close')">
    <div class="recipe-drawer">
      <header class="drawer-header">
        <div>
          <h2>📦 资产库</h2>
          <p>统一管理全部创作资产（画面积木、动效字幕、配音配乐、色调氛围、节奏讲法、3D 灵感与模型），全品类支持标准包导入/导出</p>
        </div>
        <div class="header-actions">
          <input
            ref="importInputRef"
            type="file"
            accept=".json,.zip,.mp3,.wav,.m4a,.glb,.gltf,.hdr,.tsx,.ts,.js,.glsl"
            style="display: none"
            @change="handleUnifiedImport"
          />
          <button type="button" class="btn-import-pkg" :disabled="importingPkg" @click="importInputRef?.click()">
            {{ importingPkg ? "导入中..." : "↑ 导入资产包" }}
          </button>
          <button type="button" class="btn-ghost" @click="showFormatGuide = true">
            📄 格式规范
          </button>
          <button class="btn-close" @click="emit('close')">✕</button>
        </div>
      </header>

      <nav class="drawer-tabs">
        <button :class="{ active: activeTab === 'blocks' }" @click="activeTab = 'blocks'">
          ① 画面积木 ({{ library?.visual_paradigms?.length || 13 }})
        </button>
        <button :class="{ active: activeTab === 'subtitles' }" @click="activeTab = 'subtitles'">
          ② 动效字幕 ({{ library?.subtitle_styles?.length || 6 }})
        </button>
        <button :class="{ active: activeTab === 'audio' }" @click="activeTab = 'audio'">
          ③ 配音与配乐
        </button>
        <button :class="{ active: activeTab === 'fx' }" @click="activeTab = 'fx'">
          ④ 色调与氛围 ({{ skills?.fx_styles?.length || 6 }})
        </button>
        <button :class="{ active: activeTab === 'narrative' }" @click="activeTab = 'narrative'">
          ⑤ 节奏与讲法 ({{ skills?.narrative_styles?.length || 2 }})
        </button>
        <button :class="{ active: activeTab === 'vault' }" @click="activeTab = 'vault'">
          ⑥ 🧊 3D 灵感仓库
        </button>
        <button :class="{ active: activeTab === 'create_fx' }" @click="activeTab = 'create_fx'">
          + 新建氛围预设
        </button>
      </nav>

      <div v-if="banner" class="banner" :class="banner.kind">{{ banner.text }}</div>

      <div class="drawer-body">
        <VisualBlocksTab
          v-if="activeTab === 'blocks'"
          :paradigms="library?.visual_paradigms || []"
          :selected-ids="activeParadigms"
          :workspace-opened="workspaceOpened"
          @update-selection="handleUpdateParadigms"
          @export-asset="(id) => handleUnifiedExport('visual_block', id)"
        />

        <SubtitleStyleTab
          v-else-if="activeTab === 'subtitles'"
          :styles="library?.subtitle_styles || []"
          :effects="library?.subtitle_effects || []"
          :active-style-id="activeSubtitleStyle || 'auto'"
          :font-size="activeSubtitleFontSize || 48"
          :active-effect="activeSubtitleEffect || 'auto'"
          :enabled="activeBurnSubtitles !== false"
          @select="handleSelectSubtitle"
          @update-font-size="(sz) => { emit('apply-workspace', { subtitle_font_size: sz }, `已调整字幕字号：${sz}px`); banner = { kind: 'ok', text: `字幕字号已设为 ${sz}px` }; }"
          @select-effect="(eff) => { emit('apply-workspace', { subtitle_effect: eff }, `已切换字幕特效：${eff}`); banner = { kind: 'ok', text: `字幕特效已设为 ${eff}` }; }"
          @export-asset="(id) => handleUnifiedExport('subtitle_style', id)"
          @toggle-enabled="(val) => { emit('apply-workspace', { burn_subtitles: val }, val ? '已勾选添加动效字幕' : '已取消添加字幕'); banner = { kind: 'ok', text: val ? '已启用动效字幕' : '已关闭字幕输出' }; }"
        />

        <AudioLibraryTab
          v-else-if="activeTab === 'audio'"
          :library="library"
          :workspace-opened="workspaceOpened"
          :active-bgm-track-id="activeBgmTrackId"
          :active-bgm-path="activeBgmPath"
          :active-bgm-disabled="activeBgmDisabled"
          :active-voice-path="activeVoicePath"
          :active-tts-voice="activeTtsVoice"
          :active-voice-mode="activeVoiceMode || 'tts'"
          @refresh-library="loadLibrary"
          @export-asset="(t, id) => handleUnifiedExport(t, id)"
          @apply-audio="(p, m) => { emit('apply-workspace', p, m); banner = { kind: 'ok', text: m }; }"
          @status="banner = $event"
        />

        <FxStyleTab
          v-else-if="activeTab === 'fx'"
          :fx-styles="skills?.fx_styles || []"
          :active-fx-styles="activeFxStyles"
          @select-fx-styles="emit('select-fx-styles', $event)"
          @status="banner = $event"
          @skills-changed="emit('skills-changed', $event)"
        />

        <NarrativeStyleTab
          v-else-if="activeTab === 'narrative'"
          :narrative-styles="skills?.narrative_styles || []"
          :active-narrative-id="activeNarrativeId"
          @select-narrative="emit('select-narrative', $event)"
          @status="banner = $event"
          @skills-changed="emit('skills-changed', $event)"
        />

        <ThreeVaultTab
          v-else-if="activeTab === 'vault'"
          :selected-ids="activeThreeVaultRefs || []"
          :workspace-opened="workspaceOpened"
          @update-selection="handleUpdateVaultRefs"
          @export-asset="(id) => handleUnifiedExport('three_vault', id)"
          @status="banner = $event"
        />

        <div v-else class="create-fx-wrap">
          <div class="create-fx-intro">
            <strong>💡 什么是「新建氛围预设」？</strong>
            <span>
              用来保存你专属的频道配色、光影质感与画面禁忌（例如“暗红赛博风”或“莫兰迪奶油风”）。保存后会立即出现在「④ 色调与氛围」中，可随时勾选复用或导出分享。
            </span>
          </div>
          <FxCreateForm @create-fx="(p) => { emit('create-fx', p); activeTab = 'fx'; }" />
        </div>
      </div>

      <AssetFormatGuideModal :visible="showFormatGuide" @close="showFormatGuide = false" />

      <footer class="recipe-footer">
        <div class="recipe-chips">
          <span class="chip"><strong>画面:</strong> {{ recipeSummary.blocks }}</span>
          <span class="chip"><strong>字幕:</strong> {{ recipeSummary.sub }}</span>
          <span class="chip"><strong>配音:</strong> {{ recipeSummary.voice }}</span>
          <span class="chip"><strong>配乐:</strong> {{ recipeSummary.bgm }}</span>
        </div>
        <div class="footer-btns">
          <button type="button" class="btn-ghost" :disabled="!workspaceOpened" @click="resetAllToAiAuto">
            🤖 交给 AI 全权搭配
          </button>
          <button type="button" class="btn-done" @click="emit('close')">完成</button>
        </div>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.74); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; z-index: 130; }
.recipe-drawer { width: min(1080px, 95vw); height: min(88vh, 790px); background: var(--bg-panel); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65); }
.drawer-header { padding: 14px 20px; display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid var(--border-subtle); }
.drawer-header h2 { margin: 0; font-size: 16px; }
.drawer-header p { margin: 4px 0 0; font-size: 12px; color: var(--text-secondary); }
.btn-close { background: none; border: none; color: var(--text-secondary); font-size: 18px; cursor: pointer; }
.header-actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.btn-import-pkg { padding: 6px 12px; border-radius: var(--radius-sm); border: 1px solid rgba(56, 189, 248, 0.45); background: rgba(56, 189, 248, 0.14); color: var(--accent); font-size: 12px; font-weight: 700; cursor: pointer; }
.btn-import-pkg:hover:not(:disabled) { background: rgba(56, 189, 248, 0.24); }
.drawer-tabs { display: flex; flex-wrap: wrap; gap: 7px; padding: 10px 20px; border-bottom: 1px solid var(--border-subtle); }
.drawer-tabs button { background: var(--bg-card); border: 1px solid var(--border-subtle); color: var(--text-secondary); padding: 6px 13px; border-radius: var(--radius-sm); font-size: 12px; font-weight: 600; cursor: pointer; }
.drawer-tabs button.active { color: var(--accent); border-color: var(--border-strong); background: var(--accent-soft); }
.banner { padding: 7px 20px; font-size: 12px; }
.banner.ok { background: rgba(16, 185, 129, 0.14); color: var(--success); }
.banner.err { background: rgba(239, 68, 68, 0.16); color: #fecaca; }
.drawer-body { padding: 14px 20px; overflow-y: auto; flex: 1; min-height: 0; }
.recipe-footer { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 20px; border-top: 1px solid var(--border-subtle); background: rgba(15, 23, 42, 0.72); }
.recipe-chips { display: flex; flex-wrap: wrap; gap: 8px; flex: 1; min-width: 0; }
.chip { font-size: 11px; padding: 3px 9px; border-radius: 999px; background: var(--bg-card); border: 1px solid var(--border-subtle); color: var(--text-secondary); max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip strong { color: var(--text-primary); }
.footer-btns { display: flex; gap: 8px; flex-shrink: 0; }
.btn-ghost { padding: 6px 12px; border-radius: var(--radius-sm); border: 1px solid var(--border-strong); background: transparent; color: var(--text-primary); font-size: 12px; cursor: pointer; }
.btn-done { padding: 6px 16px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #04131f; font-size: 12px; font-weight: 800; cursor: pointer; }
.create-fx-wrap { display: flex; flex-direction: column; gap: 12px; }
.create-fx-intro { padding: 10px 14px; border-radius: 8px; background: rgba(56, 189, 248, 0.1); border: 1px solid rgba(56, 189, 248, 0.28); font-size: 12px; color: #bae6fd; display: flex; flex-direction: column; gap: 4px; line-height: 1.5; }
</style>
