<script setup lang="ts">
import { ref, watch } from "vue";
import { studioApi, type SkillsPayload } from "../api/studio";
import FxCreateForm from "./skills/FxCreateForm.vue";
import FxStyleTab from "./skills/FxStyleTab.vue";
import NarrativeStyleTab from "./skills/NarrativeStyleTab.vue";

const props = defineProps<{
  visible: boolean;
  skills: SkillsPayload | null;
  activeNarrativeId: string;
  activeFxStyles: string[];
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "select-narrative", styleId: string): void;
  (e: "select-fx-styles", fxStyles: string[]): void;
  (e: "create-fx", payload: Record<string, unknown>): void;
  (e: "skills-changed", message: string): void;
}>();

const activeTab = ref<"fx" | "narrative" | "create">("fx");
const fxImportInputRef = ref<HTMLInputElement | null>(null);
const narImportInputRef = ref<HTMLInputElement | null>(null);
const narrativeTabRef = ref<InstanceType<typeof NarrativeStyleTab> | null>(null);
const statusBanner = ref<{ kind: "ok" | "err"; text: string } | null>(null);

watch(() => props.visible, (v) => { if (v) statusBanner.value = null; });

async function handleImportNarrativeZip(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  statusBanner.value = null;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    const res = await studioApi.importNarrativeStyleZip(btoa(bin));
    emit("skills-changed", `已导入叙事风格包：${res.style_id}`);
    await narrativeTabRef.value?.loadNarrativeFiles(res.style_id);
  } catch (err) {
    statusBanner.value = { kind: "err", text: `导入叙事风格失败：${(err as Error).message}` };
  } finally {
    input.value = "";
  }
}

async function handleImportFxFile(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  statusBanner.value = null;
  try {
    if (file.name.toLowerCase().endsWith(".zip")) {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      const res = await studioApi.importFxStyle({ zip_base64: btoa(bin) });
      emit("skills-changed", `已导入 ZIP 特效风格：${res.fx_style.display_name}`);
    } else {
      const parsed = JSON.parse(await file.text());
      const res = await studioApi.importFxStyle({ package: parsed });
      emit("skills-changed", `已导入 JSON 特效风格：${res.fx_style.display_name}`);
    }
  } catch (err) {
    statusBanner.value = { kind: "err", text: `导入失败：${(err as Error).message}` };
  } finally {
    input.value = "";
  }
}

function handleCreateFx(payload: Record<string, unknown>) {
  emit("create-fx", payload);
  activeTab.value = "fx";
}
</script>

<template>
  <div v-if="visible" class="modal-backdrop" @click.self="emit('close')">
    <div class="modal-drawer">
      <header class="drawer-header">
        <div>
          <h2>Skill 风格库管理中心</h2>
          <p>支持 FX 特效多选混搭、导演语法预览、叙事风格在线编辑以及标准包导入导出</p>
        </div>
        <button class="btn-close" @click="emit('close')">✕</button>
      </header>

      <nav class="drawer-tabs">
        <button :class="{ active: activeTab === 'fx' }" @click="activeTab = 'fx'">
          场景特效风格库 ({{ skills?.fx_styles?.length || 0 }})
        </button>
        <button :class="{ active: activeTab === 'narrative' }" @click="activeTab = 'narrative'">
          叙事剪辑风格 ({{ skills?.narrative_styles?.length || 0 }})
        </button>
        <button :class="{ active: activeTab === 'create' }" @click="activeTab = 'create'">
          + 新建自定义 FX 风格
        </button>

        <div class="tab-spacer" />
        <input ref="fxImportInputRef" type="file" accept=".json,.zip" style="display: none" @change="handleImportFxFile" />
        <input ref="narImportInputRef" type="file" accept=".zip" style="display: none" @change="handleImportNarrativeZip" />
        <button v-if="activeTab === 'fx'" class="btn-import" @click="fxImportInputRef?.click()">↑ 导入 FX Skill (.json/.zip)</button>
        <button v-if="activeTab === 'narrative'" class="btn-import" @click="narImportInputRef?.click()">↑ 导入叙事风格 (.zip)</button>
      </nav>

      <div v-if="statusBanner" class="status-banner" :class="statusBanner.kind">{{ statusBanner.text }}</div>

      <div class="drawer-body">
        <FxStyleTab
          v-if="activeTab === 'fx'"
          :fx-styles="skills?.fx_styles || []"
          :active-fx-styles="activeFxStyles"
          @select-fx-styles="emit('select-fx-styles', $event)"
          @status="statusBanner = $event"
          @skills-changed="emit('skills-changed', $event)"
        />
        <NarrativeStyleTab
          v-else-if="activeTab === 'narrative'"
          ref="narrativeTabRef"
          :narrative-styles="skills?.narrative_styles || []"
          :active-narrative-id="activeNarrativeId"
          @select-narrative="emit('select-narrative', $event)"
          @status="statusBanner = $event"
          @skills-changed="emit('skills-changed', $event)"
        />
        <FxCreateForm v-else @create-fx="handleCreateFx" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72); backdrop-filter: blur(4px); display: flex; justify-content: center; align-items: center; z-index: 120; }
.modal-drawer { width: min(1080px, 95vw); height: min(86vh, 780px); background: var(--bg-panel); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65); }
.drawer-header { padding: 14px 20px; display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid var(--border-subtle); }
.drawer-header h2 { margin: 0; font-size: 16px; }
.drawer-header p { margin: 4px 0 0; font-size: 12px; color: var(--text-secondary); }
.btn-close { background: none; border: none; color: var(--text-secondary); font-size: 18px; }
.drawer-tabs { display: flex; align-items: center; gap: 8px; padding: 10px 20px; border-bottom: 1px solid var(--border-subtle); }
.drawer-tabs button { background: var(--bg-card); border: 1px solid var(--border-subtle); color: var(--text-secondary); padding: 6px 12px; border-radius: var(--radius-sm); font-size: 12px; font-weight: 600; }
.drawer-tabs button.active { color: var(--accent); border-color: var(--border-strong); background: var(--accent-soft); }
.tab-spacer { flex: 1; }
.btn-import { color: var(--success) !important; border-color: rgba(16, 185, 129, 0.4) !important; background: rgba(16, 185, 129, 0.12) !important; }
.status-banner { padding: 7px 20px; font-size: 12px; }
.status-banner.ok { background: rgba(16, 185, 129, 0.14); color: var(--success); }
.status-banner.err { background: rgba(239, 68, 68, 0.16); color: #fecaca; }
.drawer-body { padding: 14px 20px; overflow-y: auto; flex: 1; min-height: 0; }
</style>
