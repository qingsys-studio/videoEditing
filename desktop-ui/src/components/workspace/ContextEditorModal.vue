<script setup lang="ts">
import type { WorkspaceContextDoc } from "../../api/studio";

defineProps<{
  visible: boolean;
  doc: WorkspaceContextDoc;
  saving: boolean;
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "save", content: string): void;
  (e: "update:content", content: string): void;
}>();
</script>

<template>
  <div v-if="visible" class="sub-modal-backdrop" @click.self="emit('close')">
    <div class="sub-modal">
      <div class="sub-head">
        <h3>项目背景与核心卖点（product-info.md）</h3>
        <button class="btn-close-sm" @click="emit('close')">✕</button>
      </div>
      <div v-if="doc.highlights?.length" class="highlights-box">
        <div class="hl-title">已提炼卖点摘要</div>
        <ul>
          <li v-for="(h, i) in doc.highlights" :key="i">{{ h }}</li>
        </ul>
      </div>
      <textarea
        :value="doc.content"
        rows="12"
        placeholder="直接粘贴或撰写产品定位、核心痛点、产品亮点与结尾 CTA..."
        @input="emit('update:content', ($event.target as HTMLTextAreaElement).value)"
      />
      <div class="sub-foot">
        <span class="sub-path">{{ doc.source_path }}</span>
        <button class="btn-save-sm" :disabled="saving" @click="emit('save', doc.content)">
          {{ saving ? "保存中..." : "保存背景文档" }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sub-modal-backdrop { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; z-index: 140; }
.sub-modal { width: min(640px, 92vw); background: var(--bg-panel); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; }
.sub-head { display: flex; justify-content: space-between; align-items: center; }
.sub-head h3 { margin: 0; font-size: 14px; }
.btn-close-sm { background: none; border: none; color: var(--text-secondary); font-size: 16px; }
.highlights-box { background: rgba(56, 189, 248, 0.08); border: 1px solid rgba(56, 189, 248, 0.25); border-radius: var(--radius-sm); padding: 8px 10px; }
.hl-title { font-size: 11px; font-weight: 700; color: var(--accent); margin-bottom: 4px; }
.highlights-box ul { margin: 0; padding-left: 16px; font-size: 11px; color: var(--text-secondary); line-height: 1.45; }
.sub-modal textarea { width: 100%; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 10px; font-size: 12px; line-height: 1.5; }
.sub-foot { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.sub-path { font-size: 11px; font-family: var(--font-mono); color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.btn-save-sm { padding: 7px 14px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #081221; font-weight: 700; font-size: 12px; flex-shrink: 0; }
</style>
