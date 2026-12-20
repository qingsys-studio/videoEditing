<script setup lang="ts">
import { computed } from "vue";

export interface MentionCandidate {
  token: string;
  label: string;
  kind: "shot" | "media" | "fx_style";
  detail?: string;
}

const props = defineProps<{
  visible: boolean;
  query: string;
  candidates: MentionCandidate[];
}>();

const emit = defineEmits<{
  (e: "select", token: string): void;
  (e: "close"): void;
}>();

const filtered = computed(() => {
  const q = (props.query || "").trim().toLowerCase();
  if (!q) return props.candidates.slice(0, 12);
  return props.candidates
    .filter(
      (c) =>
        c.token.toLowerCase().includes(q) ||
        c.label.toLowerCase().includes(q) ||
        (c.detail || "").toLowerCase().includes(q)
    )
    .slice(0, 12);
});

function kindText(k: MentionCandidate["kind"]): string {
  if (k === "shot") return "镜头";
  if (k === "media") return "素材";
  return "特效";
}
</script>

<template>
  <div v-if="visible && filtered.length" class="mention-popover">
    <div class="mention-head">
      <span>引用工作区对象（点击插入）</span>
      <button type="button" class="close-btn" @click="emit('close')">×</button>
    </div>
    <div class="mention-list">
      <button
        v-for="item in filtered"
        :key="item.token"
        type="button"
        class="mention-item"
        @mousedown.prevent="emit('select', item.token)"
      >
        <span class="kind-pill" :class="item.kind">{{ kindText(item.kind) }}</span>
        <span class="token-text">{{ item.token }}</span>
        <span class="detail-text">{{ item.detail || item.label }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.mention-popover {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: calc(100% + 6px);
  background: #0f172a;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
  z-index: 60;
  overflow: hidden;
}

.mention-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 10px;
  font-size: 11px;
  color: var(--text-muted);
  border-bottom: 1px solid var(--border-subtle);
}

.close-btn {
  border: none;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  font-size: 14px;
}

.mention-list {
  max-height: 200px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
}

.mention-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
  font-size: 12px;
}

.mention-item:hover {
  background: rgba(56, 189, 248, 0.12);
}

.kind-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  flex-shrink: 0;
}
.kind-pill.shot {
  background: rgba(56, 189, 248, 0.18);
  color: var(--accent);
}
.kind-pill.media {
  background: rgba(16, 185, 129, 0.18);
  color: var(--success);
}
.kind-pill.fx_style {
  background: rgba(168, 85, 247, 0.2);
  color: #c084fc;
}

.token-text {
  font-family: var(--font-mono);
  font-weight: 600;
  flex-shrink: 0;
}

.detail-text {
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
