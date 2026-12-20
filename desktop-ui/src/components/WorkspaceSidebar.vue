<script setup lang="ts">
import { ref, watch, computed, onMounted, onUnmounted } from "vue";
import {
  isDesktopWebView,
  postNativeMessage,
  studioApi,
  type WorkspaceContextDoc,
  type WorkspaceSnapshot,
  type SkillsPayload,
} from "../api/studio";
import ContextEditorModal from "./workspace/ContextEditorModal.vue";
import MediaAssetGrid from "./workspace/MediaAssetGrid.vue";
import { useI18n } from "../i18n";

const { dict } = useI18n();

const props = defineProps<{
  workspace: WorkspaceSnapshot | null;
  skills: SkillsPayload | null;
  loading: boolean;
}>();

const emit = defineEmits<{
  (e: "apply-workspace", payload: Record<string, unknown>): void;
  (e: "quick-create"): void;
  (e: "open-skills", tab?: "blocks" | "subtitles" | "audio" | "fx" | "narrative" | "vault"): void;
  (e: "workspace-refreshed", ws: WorkspaceSnapshot, msg?: string): void;
}>();

const uploadInputRef = ref<HTMLInputElement | null>(null);
const uploadingMedia = ref(false);
const dragOver = ref(false);

async function uploadFilesList(files: FileList | File[]) {
  const arr = Array.from(files || []).slice(0, 12);
  if (!arr.length || !props.workspace?.opened) return;
  uploadingMedia.value = true;
  try {
    const encoded = await Promise.all(
      arr.map(
        (f) =>
          new Promise<{ filename: string; content_base64: string }>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve({ filename: f.name, content_base64: String(reader.result || "") });
            reader.onerror = () => reject(new Error(`读取 ${f.name} 失败`));
            reader.readAsDataURL(f);
          })
      )
    );
    const { resolveApiUrl } = await import("../api/studio");
    const res = await fetch(resolveApiUrl("/api/workspace/upload-media"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ files: encoded }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
    emit("workspace-refreshed", data.workspace, `已添加 ${data.saved_files?.length || 0} 个素材文件`);
  } catch (err) {
    emit("workspace-refreshed", props.workspace!, `添加素材失败：${(err as Error).message}`);
  } finally {
    uploadingMedia.value = false;
    dragOver.value = false;
  }
}

function handleFilePick(ev: Event) {
  const inp = ev.target as HTMLInputElement;
  if (inp.files?.length) uploadFilesList(inp.files);
  inp.value = "";
}

function handleDrop(ev: DragEvent) {
  dragOver.value = false;
  if (ev.dataTransfer?.files?.length) uploadFilesList(ev.dataTransfer.files);
}

const desktopMode = computed(() => isDesktopWebView());
const workspacePath = ref("");
const mediaDir = ref("");
const contextPath = ref("");
const aspectMode = ref<"auto" | "16:9" | "9:16">("auto");
const burnSubtitles = ref(true);

const showContextModal = ref(false);
const contextDoc = ref<WorkspaceContextDoc>({ source_path: "", content: "", highlights: [] });
const savingContext = ref(false);

function handleNativeDialogResult(ev: { data: any }) {
  const data = ev?.data;
  if (!data || data.type !== "dialog_result" || !data.path) return;
  if (data.target === "workspace") {
    workspacePath.value = String(data.path);
    handleApply();
  } else if (data.target === "media") {
    mediaDir.value = String(data.path);
    if (workspacePath.value.trim()) handleApply();
  } else if (data.target === "context") {
    contextPath.value = String(data.path);
    if (workspacePath.value.trim()) handleApply();
  }
}

onMounted(() => window.chrome?.webview?.addEventListener("message", handleNativeDialogResult));
onUnmounted(() => window.chrome?.webview?.removeEventListener("message", handleNativeDialogResult));

function pickNative(type: "pick_folder" | "pick_file", target: "workspace" | "media" | "context") {
  postNativeMessage({ type, target });
}

watch(
  () => props.workspace,
  (ws) => {
    if (!ws) return;
    workspacePath.value = ws.workspace_root || workspacePath.value;
    const brief = ws.brief;
    if (brief) {
      mediaDir.value = brief.media?.input || "";
      contextPath.value = brief.content?.project_context?.source_path || "";
      const am = brief.format?.aspect_mode;
      if (am === "auto") aspectMode.value = "auto";
      else if (brief.format?.orientation === "horizontal") aspectMode.value = "16:9";
      else aspectMode.value = "9:16";
      burnSubtitles.value = brief.delivery?.burn_subtitles ?? brief.features?.subtitles ?? true;
    }
  },
  { immediate: true, deep: true }
);

const aspectBadge = computed(() => {
  const fmt = props.workspace?.brief?.format;
  if (!fmt) return "未初始化";
  const isLand = fmt.orientation === "horizontal" || Number(fmt.width) > Number(fmt.height);
  const label = isLand ? "16:9 横屏" : "9:16 竖屏";
  return fmt.aspect_mode === "auto" ? `${label} · 自动` : label;
});

const activeNarrativeName = computed(() => {
  const sid = props.workspace?.brief?.editing?.skill || "product-launch-kinetic";
  return props.skills?.narrative_styles.find((s) => s.style_id === sid)?.display_name || sid;
});

const activeFxDisplay = computed(() => {
  const arr: string[] = Array.isArray(props.workspace?.brief?.editing?.fx_styles)
    ? props.workspace!.brief!.editing.fx_styles
    : [props.workspace?.brief?.editing?.fx_style || "auto"];
  const rec = props.workspace?.brief?.editing?.fx_style_recommended || "";
  if (arr.length === 1 && arr[0] === "auto") {
    const found = props.skills?.fx_styles.find((f) => f.id === rec);
    return `自动 · ${found ? found.display_name : rec || "AI 推理"}`;
  }
  return arr.map((id) => props.skills?.fx_styles.find((f) => f.id === id)?.display_name || id).join(" + ");
});

function openRecentWorkspace(path: string) {
  if (!path) return;
  workspacePath.value = path;
  emit("apply-workspace", { workspace_root: path });
}

function handleApply() {
  if (!workspacePath.value.trim()) return;
  emit("apply-workspace", {
    workspace_root: workspacePath.value.trim(),
    media_dir: mediaDir.value.trim() || undefined,
    context_path: contextPath.value.trim() || undefined,
    aspect: aspectMode.value,
    burn_subtitles: burnSubtitles.value,
  });
}

async function openContextEditor() {
  if (!props.workspace?.opened) return;
  try {
    contextDoc.value = await studioApi.getWorkspaceContext();
  } catch {
    contextDoc.value = { source_path: "", content: "", highlights: [] };
  }
  showContextModal.value = true;
}

async function saveContextEditor(content: string) {
  savingContext.value = true;
  try {
    const res = await studioApi.saveWorkspaceContext(content);
    contextDoc.value = res.context;
    emit("workspace-refreshed", res.workspace, "项目背景文档已保存并同步至工作区");
    showContextModal.value = false;
  } finally {
    savingContext.value = false;
  }
}
</script>

<template>
  <aside class="sidebar">
    <section class="panel-card">
      <div class="card-header">
        <span class="card-title">{{ dict.sidebar.myProject }}</span>
        <span class="aspect-pill">{{ aspectBadge }}</span>
      </div>

      <div class="quick-proj-row">
        <button type="button" class="btn-new-proj" :disabled="loading" @click="emit('quick-create')">
          {{ dict.sidebar.quickNew }}
        </button>
        <select
          v-if="workspace?.recent_workspaces?.length"
          class="recent-select"
          value=""
          @change="openRecentWorkspace(($event.target as HTMLSelectElement).value)"
        >
          <option value="" disabled>{{ dict.sidebar.recentProjects }}</option>
          <option v-for="rw in workspace.recent_workspaces" :key="rw" :value="rw">{{ rw }}</option>
        </select>
      </div>

      <div
        v-if="workspace?.opened"
        class="dropzone"
        :class="{ over: dragOver }"
        @dragover.prevent="dragOver = true"
        @dragleave="dragOver = false"
        @drop.prevent="handleDrop"
        @click="uploadInputRef?.click()"
      >
        <input
          ref="uploadInputRef"
          type="file"
          multiple
          accept="image/*,video/*"
          style="display: none"
          @change="handleFilePick"
        />
        <span>{{ uploadingMedia ? dict.sidebar.uploading : dict.sidebar.dropHint }}</span>
      </div>

      <div class="row-controls">
        <div class="field-inline">
          <label>{{ dict.sidebar.aspectLabel }}</label>
          <select v-model="aspectMode" @change="workspace?.opened && handleApply()">
            <option value="auto">{{ dict.sidebar.aspectAuto }}</option>
            <option value="16:9">{{ dict.sidebar.aspect169 }}</option>
            <option value="9:16">{{ dict.sidebar.aspect916 }}</option>
          </select>
        </div>
        <button v-if="workspace?.opened" type="button" class="btn-context-edit" @click="openContextEditor">
          {{ dict.sidebar.storyBtn }}
        </button>
      </div>

      <details class="adv-paths">
        <summary>{{ dict.sidebar.advSummary }}</summary>
        <div class="adv-body">
          <div class="field-group">
            <label>项目目录</label>
            <div class="input-with-btn">
              <input v-model="workspacePath" type="text" placeholder="选择已有或新建项目目录" @keydown.enter="handleApply" />
              <button v-if="desktopMode" type="button" class="btn-browse" @click="pickNative('pick_folder', 'workspace')">浏览</button>
            </div>
          </div>
          <div class="field-group">
            <label>素材文件夹</label>
            <div class="input-with-btn">
              <input v-model="mediaDir" type="text" placeholder="可选：本地图片/视频目录" @keydown.enter="handleApply" />
              <button v-if="desktopMode" type="button" class="btn-browse" @click="pickNative('pick_folder', 'media')">浏览</button>
            </div>
          </div>
          <div class="field-group">
            <label>简介文档 (.md / .txt)</label>
            <div class="input-with-btn">
              <input v-model="contextPath" type="text" placeholder="可选：选择本地产品说明文档" @keydown.enter="handleApply" />
              <button v-if="desktopMode" type="button" class="btn-browse" @click="pickNative('pick_file', 'context')">选择</button>
            </div>
          </div>
          <button class="btn-primary" :disabled="loading" @click="handleApply">
            {{ loading ? "同步中..." : "加载所选目录" }}
          </button>
        </div>
      </details>
    </section>

    <section class="panel-card">
      <div class="card-header">
        <span class="card-title">{{ dict.sidebar.recipeTitle }}</span>
        <button class="btn-link" @click="emit('open-skills', 'blocks')">{{ dict.sidebar.openAssets }}</button>
      </div>
      <div class="skill-summary">
        <div class="skill-row"><span class="skill-key">{{ dict.sidebar.narrativeLabel }}</span><span class="skill-val">{{ activeNarrativeName }}</span></div>
        <div class="skill-row"><span class="skill-key">{{ dict.sidebar.fxLabel }}</span><span class="skill-val accent">{{ activeFxDisplay }}</span></div>
      </div>
    </section>

    <MediaAssetGrid :workspace="workspace" @workspace-refreshed="(ws, msg) => emit('workspace-refreshed', ws, msg)" />

    <ContextEditorModal
      :visible="showContextModal"
      :doc="contextDoc"
      :saving="savingContext"
      @close="showContextModal = false"
      @update:content="contextDoc.content = $event"
      @save="saveContextEditor"
    />
  </aside>
</template>

<style scoped>
.sidebar { display: flex; flex-direction: column; gap: 12px; padding: 12px; height: 100%; min-height: 0; min-width: 0; overflow-y: auto; overflow-x: hidden; background: var(--bg-panel); border-right: 1px solid var(--border-subtle); }
.panel-card { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.card-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.card-title { font-size: 12px; font-weight: 700; letter-spacing: 0.04em; color: var(--text-secondary); text-transform: uppercase; }
.aspect-pill { font-size: 11px; font-weight: 600; color: var(--accent); background: var(--accent-soft); padding: 2px 8px; border-radius: 999px; border: 1px solid rgba(56, 189, 248, 0.25); }
.field-group { display: flex; flex-direction: column; gap: 4px; }
.label-row { display: flex; justify-content: space-between; align-items: center; }
.field-group label, .field-inline label { font-size: 11px; color: var(--text-muted); }
.btn-link-xs { background: none; border: none; color: var(--accent); font-size: 11px; padding: 0; }
.recent-select { max-width: 145px; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: 4px; color: var(--text-secondary); font-size: 10px; padding: 1px 4px; }
.field-group input, .field-inline select { width: 100%; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 7px 9px; font-size: 12px; outline: none; }
.field-group input:focus, .field-inline select:focus { border-color: var(--border-strong); }
.input-with-btn { display: flex; gap: 6px; }
.input-with-btn input { flex: 1; min-width: 0; }
.btn-browse { flex-shrink: 0; padding: 0 9px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-card-hover); color: var(--accent); font-size: 11px; font-weight: 600; }
.row-controls { display: flex; align-items: flex-end; justify-content: space-between; gap: 10px; }
.field-inline { flex: 1; display: flex; flex-direction: column; gap: 4px; }
.toggle-wrap { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-secondary); padding-bottom: 6px; cursor: pointer; white-space: nowrap; }
.btn-primary { width: 100%; padding: 8px 12px; border-radius: var(--radius-sm); border: 1px solid rgba(56, 189, 248, 0.4); background: linear-gradient(135deg, rgba(56, 189, 248, 0.22), rgba(99, 102, 241, 0.22)); color: var(--text-primary); font-size: 12px; font-weight: 600; }
.btn-link { background: none; border: none; color: var(--accent); font-size: 12px; font-weight: 600; padding: 0; }
.skill-summary { display: flex; flex-direction: column; gap: 6px; }
.skill-row { display: flex; justify-content: space-between; align-items: center; font-size: 12px; }
.skill-key { color: var(--text-muted); }
.skill-val { color: var(--text-primary); font-weight: 500; max-width: 185px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.skill-val.accent { color: var(--accent); }
.quick-proj-row { display: flex; gap: 6px; align-items: center; }
.btn-new-proj { flex: 1; padding: 8px 10px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #04131f; font-size: 12px; font-weight: 800; cursor: pointer; }
.dropzone { padding: 10px 8px; border-radius: var(--radius-sm); border: 1px dashed rgba(56, 189, 248, 0.35); background: rgba(15, 23, 42, 0.45); color: #94a3b8; font-size: 11px; text-align: center; cursor: pointer; }
.dropzone.over, .dropzone:hover { border-color: var(--accent); color: #e2e8f0; background: rgba(56, 189, 248, 0.08); }
.btn-context-edit { padding: 7px 10px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-primary); font-size: 11.5px; cursor: pointer; white-space: nowrap; }
.adv-paths summary { font-size: 11px; color: var(--text-muted); cursor: pointer; user-select: none; }
.adv-body { display: flex; flex-direction: column; gap: 8px; margin-top: 8px; }
</style>
