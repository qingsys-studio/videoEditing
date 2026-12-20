<script setup lang="ts">
import { ref } from "vue";
import { resolveApiUrl, studioApi, type MediaAssetItem, type WorkspaceSnapshot } from "../../api/studio";

const props = defineProps<{
  workspace: WorkspaceSnapshot | null;
}>();

const emit = defineEmits<{
  (e: "workspace-refreshed", ws: WorkspaceSnapshot, msg?: string): void;
}>();

const selectedAsset = ref<MediaAssetItem | null>(null);
const assetNoteDraft = ref("");
const savingNote = ref(false);
const reauditing = ref(false);

async function handleReauditMedia() {
  if (!props.workspace?.opened || reauditing.value) return;
  reauditing.value = true;
  try {
    const res = await studioApi.reauditMedia(true);
    emit("workspace-refreshed", res.workspace, res.summary);
  } catch (err) {
    emit("workspace-refreshed", props.workspace, `重新识意失败：${(err as Error).message}`);
  } finally {
    reauditing.value = false;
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
  <section class="panel-card media-section">
    <div class="card-header">
      <span class="card-title">素材资产 ({{ workspace?.media_assets?.length || 0 }})</span>
      <button v-if="workspace?.opened" type="button" class="btn-link-xs" :disabled="reauditing" @click="handleReauditMedia">
        {{ reauditing ? "识意中..." : "↻ 重新识意" }}
      </button>
    </div>

    <div v-if="workspace?.media_assets?.length" class="media-grid">
      <div
        v-for="asset in workspace.media_assets"
        :key="asset.absolute_path"
        class="media-thumb"
        :title="asset.semantic_description || '点击查看素材并补充画面说明'"
        @click="openAssetInspector(asset)"
      >
        <img v-if="asset.category === 'image'" :src="resolveApiUrl(asset.preview_url)" :alt="asset.filename" loading="lazy" />
        <div v-else class="video-placeholder"><span>VIDEO</span></div>
        <div class="thumb-meta">
          <span class="thumb-name">{{ asset.filename }}</span>
          <span v-if="asset.width && asset.height" class="thumb-dim">{{ asset.width }}×{{ asset.height }}</span>
        </div>
        <span class="ai-tag" :class="asset.has_real_description ? 'done' : 'pending'">
          {{ asset.has_real_description ? "已识意" : "待识意" }}
        </span>
      </div>
    </div>
    <div v-else class="empty-hint">打开工作空间并绑定素材目录后，此处自动展示缩略图与真实多模态识意状态。</div>

    <div v-if="selectedAsset" class="sub-modal-backdrop" @click.self="selectedAsset = null">
      <div class="sub-modal">
        <div class="sub-head">
          <h3>素材画面识意：{{ selectedAsset.filename }}</h3>
          <button class="btn-close-sm" @click="selectedAsset = null">✕</button>
        </div>
        <img v-if="selectedAsset.category === 'image'" :src="resolveApiUrl(selectedAsset.preview_url)" class="inspect-img" />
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
  </section>
</template>

<style scoped>
.panel-card { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.media-section { flex: 1; min-height: 160px; }
.card-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.card-title { font-size: 12px; font-weight: 700; letter-spacing: 0.04em; color: var(--text-secondary); text-transform: uppercase; }
.btn-link-xs { background: none; border: none; color: var(--accent); font-size: 11px; padding: 0; }
.media-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.media-thumb { position: relative; border-radius: var(--radius-sm); overflow: hidden; border: 1px solid var(--border-subtle); background: var(--bg-input); display: flex; flex-direction: column; cursor: pointer; }
.media-thumb:hover { border-color: var(--border-strong); }
.media-thumb img { width: 100%; height: 74px; object-fit: cover; display: block; }
.video-placeholder { height: 74px; display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700; color: var(--accent); background: rgba(56, 189, 248, 0.08); }
.thumb-meta { padding: 5px 6px; display: flex; flex-direction: column; gap: 2px; }
.thumb-name { font-size: 11px; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.thumb-dim { font-size: 10px; color: var(--text-muted); font-family: var(--font-mono); }
.ai-tag { position: absolute; top: 4px; right: 4px; font-size: 9px; font-weight: 700; padding: 1px 5px; border-radius: 4px; }
.ai-tag.done { color: #ecfdf5; background: rgba(16, 185, 129, 0.88); }
.ai-tag.pending { color: #cbd5e1; background: rgba(30, 41, 59, 0.85); border: 1px solid rgba(148, 163, 184, 0.35); }
.empty-hint { font-size: 12px; color: var(--text-muted); line-height: 1.5; }
.sub-modal-backdrop { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; z-index: 140; }
.sub-modal { width: min(640px, 92vw); background: var(--bg-panel); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; }
.sub-head { display: flex; justify-content: space-between; align-items: center; }
.sub-head h3 { margin: 0; font-size: 14px; }
.btn-close-sm { background: none; border: none; color: var(--text-secondary); font-size: 16px; }
.inspect-img { width: 100%; max-height: 240px; object-fit: contain; background: #000; border-radius: var(--radius-sm); }
.inspect-meta { font-size: 11px; color: var(--text-muted); }
.sub-modal textarea { width: 100%; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 10px; font-size: 12px; line-height: 1.5; }
.sub-foot { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.sub-path { font-size: 11px; font-family: var(--font-mono); color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.btn-save-sm { padding: 7px 14px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #081221; font-weight: 700; font-size: 12px; flex-shrink: 0; }
</style>
