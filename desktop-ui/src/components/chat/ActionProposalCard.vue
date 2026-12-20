<script setup lang="ts">
import { computed, ref } from "vue";
import type { ActionProposalItem } from "../../services/apiClient";

const props = defineProps<{
  proposal: ActionProposalItem;
}>();

const emit = defineEmits<{
  (e: "confirm", proposalId: string): void;
  (e: "reject", proposalId: string): void;
}>();

const submitting = ref(false);

const statusLabel = computed(() => {
  const st = props.proposal.status;
  if (st === "PENDING") return "待确认";
  if (st === "CONFIRMED") return "已执行";
  if (st === "REJECTED") return "已取消";
  if (st === "EXPIRED") return "已过期";
  return "执行失败";
});

const statusClass = computed(() => {
  const st = props.proposal.status;
  if (st === "CONFIRMED") return "ok";
  if (st === "PENDING") return "pending";
  if (st === "FAILED") return "danger";
  return "muted";
});

const PARAM_LABELS: Record<string, string> = {
  goal: "核心目标",
  duration_sec: "目标时长(秒)",
  aspect: "画幅",
  style_id: "叙事风格",
  fx_styles: "特效风格",
  visual_paradigms: "视觉范式混搭",
  subtitle_style: "字幕皮肤",
  bgm_track_id: "配乐曲目",
  voice_id: "配音音色",
  burn_subtitles: "烧录字幕",
  shot_id: "目标镜头",
};

const paramEntries = computed(() => {
  const p = props.proposal.params || {};
  return Object.entries(p)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => ({
      key: PARAM_LABELS[k] || k,
      value: Array.isArray(v) ? v.join(" + ") : typeof v === "object" ? JSON.stringify(v) : String(v),
    }));
});

function onConfirm() {
  if (submitting.value || props.proposal.status !== "PENDING") return;
  submitting.value = true;
  emit("confirm", props.proposal.proposal_id);
  setTimeout(() => {
    submitting.value = false;
  }, 1500);
}

function onReject() {
  if (submitting.value || props.proposal.status !== "PENDING") return;
  submitting.value = true;
  emit("reject", props.proposal.proposal_id);
  setTimeout(() => {
    submitting.value = false;
  }, 1000);
}
</script>

<template>
  <div class="proposal-card" :class="statusClass">
    <div class="proposal-header">
      <div class="proposal-title-row">
        <span class="proposal-badge">提案</span>
        <strong class="proposal-title">{{ proposal.title }}</strong>
      </div>
      <span class="status-tag" :class="statusClass">{{ statusLabel }}</span>
    </div>

    <div class="proposal-summary">{{ proposal.summary }}</div>

    <div v-if="paramEntries.length" class="proposal-params">
      <div v-for="item in paramEntries" :key="item.key" class="param-chip">
        <span class="param-k">{{ item.key }}:</span>
        <span class="param-v">{{ item.value }}</span>
      </div>
    </div>

    <div v-if="proposal.result_message" class="proposal-result" :class="statusClass">
      {{ proposal.result_message }}
    </div>

    <div v-if="proposal.status === 'PENDING'" class="proposal-actions">
      <button type="button" class="btn-confirm" :disabled="submitting" @click="onConfirm">
        {{ submitting ? "执行中..." : "✓ 确认执行" }}
      </button>
      <button type="button" class="btn-reject" :disabled="submitting" @click="onReject">
        取消
      </button>
    </div>
  </div>
</template>

<style scoped>
.proposal-card {
  margin-top: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: rgba(15, 23, 42, 0.78);
  border: 1px solid rgba(56, 189, 248, 0.32);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.proposal-card.ok {
  border-color: rgba(16, 185, 129, 0.4);
}
.proposal-card.danger {
  border-color: rgba(239, 68, 68, 0.45);
}
.proposal-card.muted {
  border-color: var(--border-subtle);
  opacity: 0.78;
}

.proposal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.proposal-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.proposal-badge {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(56, 189, 248, 0.18);
  color: var(--accent);
}

.proposal-title {
  font-size: 12px;
  color: var(--text-primary);
}

.status-tag {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
}
.status-tag.pending {
  color: #fbbf24;
  background: rgba(245, 158, 11, 0.16);
}
.status-tag.ok {
  color: var(--success);
  background: rgba(16, 185, 129, 0.16);
}
.status-tag.danger {
  color: var(--danger);
  background: rgba(239, 68, 68, 0.16);
}
.status-tag.muted {
  color: var(--text-muted);
  background: rgba(148, 163, 184, 0.14);
}

.proposal-summary {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
}

.proposal-params {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.param-chip {
  font-size: 11px;
  font-family: var(--font-mono);
  padding: 2px 7px;
  border-radius: 4px;
  background: rgba(30, 41, 59, 0.9);
  border: 1px solid var(--border-subtle);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.param-k {
  color: var(--text-muted);
  margin-right: 4px;
}
.param-v {
  color: var(--text-primary);
}

.proposal-result {
  font-size: 11px;
  padding: 6px 8px;
  border-radius: var(--radius-sm);
  background: rgba(16, 185, 129, 0.08);
  color: var(--text-secondary);
}
.proposal-result.danger {
  background: rgba(239, 68, 68, 0.1);
  color: #fca5a5;
}

.proposal-actions {
  display: flex;
  gap: 8px;
  padding-top: 2px;
}

.btn-confirm {
  padding: 5px 12px;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--accent);
  color: #04131f;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}
.btn-confirm:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-reject {
  padding: 5px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-secondary);
  font-size: 11px;
  cursor: pointer;
}
</style>
