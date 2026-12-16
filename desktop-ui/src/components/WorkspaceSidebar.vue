<script setup lang="ts">
import { ref, watch, computed, onMounted, onUnmounted } from "vue";
import {
  isDesktopWebView,
  postNativeMessage,
  resolveApiUrl,
  studioApi,
  type MediaAssetItem,
  type WorkspaceContextDoc,
  type WorkspaceSnapshot,
  type SkillsPayload,
} from "../api/studio";

const props = defineProps<{
  workspace: WorkspaceSnapshot | null;
  skills: SkillsPayload | null;
  loading: boolean;
}>();

const emit = defineEmits<{
  (e: "apply-workspace", payload: Record<string, unknown>): void;
  (e: "open-skills"): void;
  (e: "workspace-refreshed", ws: WorkspaceSnapshot, msg?: string): void;
}>();

const desktopMode = computed(() => isDesktopWebView());
const workspacePath = ref("");
const mediaDir = ref("");
const contextPath = ref("");
const aspectMode = ref<"auto" | "16:9" | "9:16">("auto");
const burnSubtitles = ref(true);

// 项目背景编辑抽屉
const showContextModal = ref(false);
const contextDoc = ref<WorkspaceContextDoc>({ source_path: "", content: "", highlights: [] });
const savingContext = ref(false);

// 素材识意详情 & 备注弹窗
const selectedAsset = ref<MediaAssetItem | null>(null);
const assetNoteDraft = ref("");
const savingNote = ref(false);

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

onMounted(() => {
  window.chrome?.webview?.addEventListener("message", handleNativeDialogResult);
});

onUnmounted(() => {
  window.chrome?.webview?.removeEventListener("message", handleNativeDialogResult);
});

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
      if (am === "auto") {
        aspectMode.value = "auto";
      } else if (brief.format?.orientation === "horizontal") {
        aspectMode.value = "16:9";
      } else {
        aspectMode.value = "9:16";
      }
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
  const found = props.skills?.narrative_styles.find((s) => s.style_id === sid);
  return found ? found.display_name : sid;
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
  return arr
    .map((id) => props.skills?.fx_styles.find((f) => f.id === id)?.display_name || id)
    .join(" + ");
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
    showContextModal.value = true;
  } catch {
    contextDoc.value = { source_path: "", content: "", highlights: [] };
    showContextModal.value = true;
  }
}

async function saveContextEditor() {
  savingContext.value = true;
  try {
    const res = await studioApi.saveWorkspaceContext(contextDoc.value.content);
    contextDoc.value = res.context;
    emit("workspace-refreshed", res.workspace, "项目背景文档已保存并同步至工作区");
    showContextModal.value = false;
  } finally {
    savingContext.value = false;
  }
}

function openAssetInspector(asset: MediaAssetItem) {
  selectedAsset.value = asset;
  assetNoteDraft.value = asset.semantic_description || "";
}

async function saveAssetNote() {
  if (!selectedAsset.value) return;
  savingNote.value = true;
  try {
    const res = await studioApi.saveMediaNote(selectedAsset.value.filename, assetNoteDraft.value);
    emit("workspace-refreshed", res.workspace, `已更新素材 ${selectedAsset.value.filename} 的画面识意备注`);
    selectedAsset.value = null;
  } finally {
    savingNote.value = false;
  }
}
</script>

<template>
  <aside class="sidebar">
    <!-- 工作空间卡片 -->
    <section class="panel-card">
      <div class="card-header">
        <span class="card-title">工作空间与输出设置</span>
        <span class="aspect-pill">{{ aspectBadge }}</span>
      </div>

      <div class="field-group">
        <div class="label-row">
          <label>工作区目录</label>
          <select
            v-if="workspace?.recent_workspaces?.length"
            class="recent-select"
            value=""
            @change="openRecentWorkspace(($event.target as HTMLSelectElement).value)"
          >
            <option value="" disabled>最近打开...</option>
            <option v-for="rw in workspace.recent_workspaces" :key="rw" :value="rw">
              {{ rw }}
            </option>
          </select>
        </div>
        <div class="input-with-btn">
          <input
            v-model="workspacePath"
            type="text"
            placeholder="请选择或新建生产工作空间目录"
            @keydown.enter="handleApply"
          />
          <button v-if="desktopMode" type="button" class="btn-browse" @click="pickNative('pick_folder', 'workspace')">
            浏览
          </button>
        </div>
      </div>

      <div class="field-group">
        <label>素材目录 (media)</label>
        <div class="input-with-btn">
          <input
            v-model="mediaDir"
            type="text"
            placeholder="请选择存放截图/视频素材的目录"
            @keydown.enter="handleApply"
          />
          <button v-if="desktopMode" type="button" class="btn-browse" @click="pickNative('pick_folder', 'media')">
            浏览
          </button>
        </div>
      </div>

      <div class="field-group">
        <div class="label-row">
          <label>项目背景文档 (product-info.md)</label>
          <button
            v-if="workspace?.opened"
            type="button"
            class="btn-link-xs"
            @click="openContextEditor"
          >
            查看 / 编辑正文
          </button>
        </div>
        <div class="input-with-btn">
          <input
            v-model="contextPath"
            type="text"
            placeholder="可选：README.md 或点击上方直接编辑"
            @keydown.enter="handleApply"
          />
          <button v-if="desktopMode" type="button" class="btn-browse" @click="pickNative('pick_file', 'context')">
            选择
          </button>
        </div>
      </div>

      <div class="row-controls">
        <div class="field-inline">
          <label>画幅策略</label>
          <select v-model="aspectMode">
            <option value="auto">Auto 自适应</option>
            <option value="16:9">16:9 横屏</option>
            <option value="9:16">9:16 竖屏</option>
          </select>
        </div>

        <label class="toggle-wrap">
          <input v-model="burnSubtitles" type="checkbox" />
          <span>烧录底部字幕</span>
        </label>
      </div>

      <button class="btn-primary" :disabled="loading" @click="handleApply">
        {{ loading ? "同步中..." : "应用工作空间配置" }}
      </button>
    </section>

    <!-- Skill 风格库入口 -->
    <section class="panel-card">
      <div class="card-header">
        <span class="card-title">Skill 风格引擎</span>
        <button class="btn-link" @click="emit('open-skills')">管理 / 导入导出 →</button>
      </div>
      <div class="skill-summary">
        <div class="skill-row">
          <span class="skill-key">叙事风格</span>
          <span class="skill-val">{{ activeNarrativeName }}</span>
        </div>
        <div class="skill-row">
          <span class="skill-key">特效风格</span>
          <span class="skill-val accent">{{ activeFxDisplay }}</span>
        </div>
      </div>
    </section>

    <!-- 素材网格预览（真实识意状态 + 点击查看/编辑） -->
    <section class="panel-card media-section">
      <div class="card-header">
        <span class="card-title">素材资产 ({{ workspace?.media_assets?.length || 0 }})</span>
        <span class="hint-xs">点击查看/备注</span>
      </div>
      <div v-if="workspace?.media_assets?.length" class="media-grid">
        <div
          v-for="asset in workspace.media_assets"
          :key="asset.absolute_path"
          class="media-thumb"
          :title="asset.semantic_description || '点击查看素材并补充画面说明'"
          @click="openAssetInspector(asset)"
        >
          <img
            v-if="asset.category === 'image'"
            :src="resolveApiUrl(asset.preview_url)"
            :alt="asset.filename"
            loading="lazy"
          />
          <div v-else class="video-placeholder">
            <span>VIDEO</span>
          </div>
          <div class="thumb-meta">
            <span class="thumb-name">{{ asset.filename }}</span>
            <span v-if="asset.width && asset.height" class="thumb-dim">
              {{ asset.width }}×{{ asset.height }}
            </span>
          </div>
          <span
            class="ai-tag"
            :class="asset.has_real_description ? 'done' : 'pending'"
          >
            {{ asset.has_real_description ? "已识意" : "待识意" }}
          </span>
        </div>
      </div>
      <div v-else class="empty-hint">打开工作空间并绑定素材目录后，此处自动展示缩略图与真实多模态识意状态。</div>
    </section>

    <!-- 项目背景可视化编辑抽屉 -->
    <div v-if="showContextModal" class="sub-modal-backdrop" @click.self="showContextModal = false">
      <div class="sub-modal">
        <div class="sub-head">
          <h3>项目背景与核心卖点（product-info.md）</h3>
          <button class="btn-close-sm" @click="showContextModal = false">✕</button>
        </div>
        <div v-if="contextDoc.highlights?.length" class="highlights-box">
          <div class="hl-title">已提炼卖点摘要</div>
          <ul>
            <li v-for="(h, i) in contextDoc.highlights" :key="i">{{ h }}</li>
          </ul>
        </div>
        <textarea
          v-model="contextDoc.content"
          rows="12"
          placeholder="直接粘贴或撰写产品定位、核心痛点、产品亮点与结尾 CTA..."
        />
        <div class="sub-foot">
          <span class="sub-path">{{ contextDoc.source_path }}</span>
          <button class="btn-save-sm" :disabled="savingContext" @click="saveContextEditor">
            {{ savingContext ? "保存中..." : "保存背景文档" }}
          </button>
        </div>
      </div>
    </div>

    <!-- 素材识意详情与备注弹窗 -->
    <div v-if="selectedAsset" class="sub-modal-backdrop" @click.self="selectedAsset = null">
      <div class="sub-modal">
        <div class="sub-head">
          <h3>素材画面识意：{{ selectedAsset.filename }}</h3>
          <button class="btn-close-sm" @click="selectedAsset = null">✕</button>
        </div>
        <img
          v-if="selectedAsset.category === 'image'"
          :src="resolveApiUrl(selectedAsset.preview_url)"
          class="inspect-img"
        />
        <div class="inspect-meta">
          分辨率：{{ selectedAsset.width || "?" }}×{{ selectedAsset.height || "?" }} · 来源：
          {{ selectedAsset.description_source || "尚未识意（可手动补充或配置视觉模型自动识别）" }}
        </div>
        <textarea
          v-model="assetNoteDraft"
          rows="4"
          placeholder="输入该画面的真实业务内容与 UI 亮点（保存后写入 media-manifest.yaml 供 AI 导演精准规划）"
        />
        <div class="sub-foot">
          <span class="sub-path">{{ selectedAsset.relative_path }}</span>
          <button class="btn-save-sm" :disabled="savingNote" @click="saveAssetNote">
            {{ savingNote ? "保存中..." : "保存画面备注" }}
          </button>
        </div>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px;
  height: 100%;
  overflow-y: auto;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-subtle);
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
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.card-title {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--text-secondary);
  text-transform: uppercase;
}

.hint-xs {
  font-size: 10px;
  color: var(--text-muted);
}

.aspect-pill {
  font-size: 11px;
  font-weight: 600;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.25);
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.field-group label,
.field-inline label {
  font-size: 11px;
  color: var(--text-muted);
}

.btn-link-xs {
  background: none;
  border: none;
  color: var(--accent);
  font-size: 11px;
  padding: 0;
}

.recent-select {
  max-width: 145px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  color: var(--text-secondary);
  font-size: 10px;
  padding: 1px 4px;
}

.field-group input,
.field-inline select {
  width: 100%;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 7px 9px;
  font-size: 12px;
  outline: none;
}

.field-group input:focus,
.field-inline select:focus {
  border-color: var(--border-strong);
}

.input-with-btn {
  display: flex;
  gap: 6px;
}

.input-with-btn input {
  flex: 1;
  min-width: 0;
}

.btn-browse {
  flex-shrink: 0;
  padding: 0 9px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-card-hover);
  color: var(--accent);
  font-size: 11px;
  font-weight: 600;
}

.row-controls {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 10px;
}

.field-inline {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.toggle-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-secondary);
  padding-bottom: 6px;
  cursor: pointer;
  white-space: nowrap;
}

.btn-primary {
  width: 100%;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  border: 1px solid rgba(56, 189, 248, 0.4);
  background: linear-gradient(135deg, rgba(56, 189, 248, 0.22), rgba(99, 102, 241, 0.22));
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
}

.btn-link {
  background: none;
  border: none;
  color: var(--accent);
  font-size: 12px;
  font-weight: 600;
  padding: 0;
}

.skill-summary {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.skill-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}

.skill-key {
  color: var(--text-muted);
}

.skill-val {
  color: var(--text-primary);
  font-weight: 500;
  max-width: 185px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-val.accent {
  color: var(--accent);
}

.media-section {
  flex: 1;
  min-height: 160px;
}

.media-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.media-thumb {
  position: relative;
  border-radius: var(--radius-sm);
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  background: var(--bg-input);
  display: flex;
  flex-direction: column;
  cursor: pointer;
}

.media-thumb:hover {
  border-color: var(--border-strong);
}

.media-thumb img {
  width: 100%;
  height: 74px;
  object-fit: cover;
  display: block;
}

.video-placeholder {
  height: 74px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
  background: rgba(56, 189, 248, 0.08);
}

.thumb-meta {
  padding: 5px 6px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.thumb-name {
  font-size: 11px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thumb-dim {
  font-size: 10px;
  color: var(--text-muted);
  font-family: var(--font-mono);
}

.ai-tag {
  position: absolute;
  top: 4px;
  right: 4px;
  font-size: 9px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 4px;
}

.ai-tag.done {
  color: #ecfdf5;
  background: rgba(16, 185, 129, 0.88);
}

.ai-tag.pending {
  color: #cbd5e1;
  background: rgba(30, 41, 59, 0.85);
  border: 1px solid rgba(148, 163, 184, 0.35);
}

.empty-hint {
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.5;
}

.sub-modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(2, 6, 23, 0.72);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 140;
}

.sub-modal {
  width: min(640px, 92vw);
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.sub-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.sub-head h3 {
  margin: 0;
  font-size: 14px;
}

.btn-close-sm {
  background: none;
  border: none;
  color: var(--text-secondary);
  font-size: 16px;
}

.highlights-box {
  background: rgba(56, 189, 248, 0.08);
  border: 1px solid rgba(56, 189, 248, 0.25);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
}

.hl-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
  margin-bottom: 4px;
}

.highlights-box ul {
  margin: 0;
  padding-left: 16px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.45;
}

.sub-modal textarea {
  width: 100%;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 10px;
  font-size: 12px;
  line-height: 1.5;
}

.inspect-img {
  width: 100%;
  max-height: 240px;
  object-fit: contain;
  background: #000;
  border-radius: var(--radius-sm);
}

.inspect-meta {
  font-size: 11px;
  color: var(--text-muted);
}

.sub-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.sub-path {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.btn-save-sm {
  padding: 7px 14px;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--accent);
  color: #081221;
  font-weight: 700;
  font-size: 12px;
  flex-shrink: 0;
}
</style>
