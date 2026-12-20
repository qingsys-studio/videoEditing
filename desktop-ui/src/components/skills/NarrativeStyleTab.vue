<script setup lang="ts">
import { ref, watch } from "vue";
import { studioApi, type NarrativeStyleFileItem, type NarrativeStyleItem } from "../../api/studio";

const props = defineProps<{
  narrativeStyles: NarrativeStyleItem[];
  activeNarrativeId: string;
  initialStyleId?: string;
}>();

const emit = defineEmits<{
  (e: "select-narrative", styleId: string): void;
  (e: "status", payload: { kind: "ok" | "err"; text: string }): void;
  (e: "skills-changed", message: string): void;
}>();

const editingStyleId = ref("");
const narrativeFiles = ref<NarrativeStyleFileItem[]>([]);
const activeFileRel = ref("");
const activeFileContent = ref("");
const loadingFiles = ref(false);
const savingFile = ref(false);

async function loadNarrativeFiles(styleId: string) {
  editingStyleId.value = styleId;
  loadingFiles.value = true;
  try {
    const res = await studioApi.getNarrativeStyleFiles(styleId);
    narrativeFiles.value = res.files || [];
    if (narrativeFiles.value.length) {
      selectNarrativeFile(narrativeFiles.value[0]);
    } else {
      activeFileRel.value = "";
      activeFileContent.value = "";
    }
  } catch (err) {
    emit("status", { kind: "err", text: `加载风格文件失败：${(err as Error).message}` });
  } finally {
    loadingFiles.value = false;
  }
}

function selectNarrativeFile(f: NarrativeStyleFileItem) {
  activeFileRel.value = f.rel_path;
  activeFileContent.value = f.content;
}

async function saveNarrativeFile() {
  if (!editingStyleId.value || !activeFileRel.value) return;
  savingFile.value = true;
  try {
    await studioApi.saveNarrativeStyleFile(editingStyleId.value, activeFileRel.value, activeFileContent.value);
    const target = narrativeFiles.value.find((x) => x.rel_path === activeFileRel.value);
    if (target) target.content = activeFileContent.value;
    emit("status", { kind: "ok", text: `已保存 ${editingStyleId.value}/${activeFileRel.value}` });
    emit("skills-changed", `已更新叙事风格文件 ${activeFileRel.value}`);
  } catch (err) {
    emit("status", { kind: "err", text: `保存失败：${(err as Error).message}` });
  } finally {
    savingFile.value = false;
  }
}

async function handleExportNarrativeZip(styleId: string) {
  try {
    const res = await studioApi.exportNarrativeStyleZip(styleId);
    const bin = atob(res.zip_base64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    const blob = new Blob([arr], { type: "application/zip" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = res.filename;
    a.click();
    URL.revokeObjectURL(url);
    emit("skills-changed", `已导出叙事风格包：${res.filename}`);
  } catch (err) {
    emit("status", { kind: "err", text: `导出失败：${(err as Error).message}` });
  }
}

watch(
  () => props.initialStyleId || props.activeNarrativeId,
  (sid) => {
    if (sid && sid !== editingStyleId.value) loadNarrativeFiles(sid);
  },
  { immediate: true }
);

defineExpose({ loadNarrativeFiles });
</script>

<template>
  <div class="narrative-split">
    <div class="nar-left">
      <div
        v-for="st in narrativeStyles"
        :key="st.style_id"
        class="nar-style-item"
        :class="{ active: editingStyleId === st.style_id }"
        @click="loadNarrativeFiles(st.style_id)"
      >
        <div class="nar-style-top">
          <strong>{{ st.display_name }}</strong>
          <span v-if="activeNarrativeId === st.style_id" class="active-dot">当前激活</span>
        </div>
        <div class="fx-id">{{ st.style_id }}</div>
        <div class="nar-style-btns">
          <button
            class="btn-tiny"
            @click.stop="emit('select-narrative', st.style_id); loadNarrativeFiles(st.style_id)"
          >
            设为当前
          </button>
          <button class="btn-tiny ghost" @click.stop="handleExportNarrativeZip(st.style_id)">↓ 导出 ZIP</button>
        </div>
      </div>

      <div v-if="narrativeFiles.length" class="file-tree">
        <div class="tree-title">内部契约文件 ({{ narrativeFiles.length }})</div>
        <button
          v-for="f in narrativeFiles"
          :key="f.rel_path"
          class="file-item"
          :class="{ active: activeFileRel === f.rel_path }"
          @click="selectNarrativeFile(f)"
        >
          {{ f.rel_path }}
        </button>
      </div>
    </div>

    <div class="nar-right">
      <div class="editor-head">
        <span class="mono">{{ editingStyleId }} / {{ activeFileRel || "请选择左侧文件" }}</span>
        <button class="btn-apply-fx" :disabled="!activeFileRel || savingFile" @click="saveNarrativeFile">
          {{ savingFile ? "校验并保存中..." : "保存文件（YAML 自动校验）" }}
        </button>
      </div>
      <div v-if="loadingFiles" class="loading-tip">正在读取风格契约文件...</div>
      <textarea
        v-else
        v-model="activeFileContent"
        class="code-editor"
        spellcheck="false"
        placeholder="选择左侧叙事风格及其内部文件以在线查看与编辑..."
      />
    </div>
  </div>
</template>

<style scoped>
.narrative-split { display: grid; grid-template-columns: 290px minmax(0, 1fr); gap: 14px; height: 100%; min-height: 480px; }
.nar-left { display: flex; flex-direction: column; gap: 8px; overflow-y: auto; padding-right: 4px; }
.nar-style-item { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 10px; cursor: pointer; }
.nar-style-item.active { border-color: var(--accent); background: var(--bg-card-hover); }
.nar-style-top { display: flex; justify-content: space-between; align-items: center; font-size: 12px; }
.active-dot { font-size: 10px; color: var(--success); font-weight: 700; }
.fx-id { font-size: 10px; color: var(--text-muted); font-family: var(--font-mono); margin-top: 2px; }
.nar-style-btns { margin-top: 8px; display: flex; gap: 6px; }
.btn-tiny { padding: 4px 8px; font-size: 11px; border-radius: 4px; border: 1px solid var(--border-strong); background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.btn-tiny.ghost { border-color: var(--border-subtle); background: var(--bg-input); color: var(--text-secondary); }
.file-tree { margin-top: 6px; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 8px; display: flex; flex-direction: column; gap: 4px; }
.tree-title { font-size: 11px; font-weight: 700; color: var(--text-muted); margin-bottom: 4px; }
.file-item { text-align: left; background: transparent; border: 1px solid transparent; color: var(--text-secondary); font-family: var(--font-mono); font-size: 11px; padding: 5px 8px; border-radius: 4px; }
.file-item:hover { background: var(--bg-card); color: var(--text-primary); }
.file-item.active { background: var(--accent-soft); border-color: var(--border-strong); color: var(--accent); }
.nar-right { display: flex; flex-direction: column; gap: 8px; min-height: 0; }
.editor-head { display: flex; justify-content: space-between; align-items: center; }
.mono { font-family: var(--font-mono); font-size: 12px; color: var(--accent); }
.btn-apply-fx { padding: 6px 14px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #081221; font-weight: 700; font-size: 12px; }
.btn-apply-fx:disabled { opacity: 0.45; cursor: not-allowed; }
.code-editor { flex: 1; min-height: 420px; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 12px; font-family: var(--font-mono); font-size: 12px; line-height: 1.55; resize: none; }
.loading-tip { font-size: 12px; color: var(--text-muted); padding: 20px; }
</style>
