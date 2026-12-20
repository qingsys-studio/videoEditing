<script setup lang="ts">
import { computed, ref } from "vue";
import type { DecisionMenuItem } from "../../services/apiClient";

const props = defineProps<{
  menu: DecisionMenuItem;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  (e: "submit-decision", replyText: string): void;
}>();

const selectedIds = ref<string[]>(
  props.menu.options.filter((o) => o.recommended).slice(0, 1).map((o) => o.id)
);
const customNote = ref("");
const submitted = ref(props.menu.status === "ANSWERED");
const submittedSummary = ref("");

const canSubmit = computed(() => {
  if (props.disabled || submitted.value) return false;
  return selectedIds.value.length > 0 || customNote.value.trim().length > 0;
});

function toggleOption(id: string) {
  if (props.disabled || submitted.value) return;
  if (props.menu.multi_select) {
    if (selectedIds.value.includes(id)) {
      selectedIds.value = selectedIds.value.filter((x) => x !== id);
    } else {
      selectedIds.value = [...selectedIds.value, id];
    }
  } else {
    selectedIds.value = [id];
  }
}

function submitDecision() {
  if (!canSubmit.value) return;
  const picked = props.menu.options.filter((o) => selectedIds.value.includes(o.id));
  const parts: string[] = [];
  if (picked.length > 0) {
    const labels = picked.map((o) => `「${o.label}」`).join("、");
    parts.push(`关于「${props.menu.title}」，我选择：${labels}`);
  }
  const extra = customNote.value.trim();
  if (extra) {
    parts.push(`补充要求：${extra}`);
  }
  const finalReply = parts.join("；");
  submitted.value = true;
  submittedSummary.value = finalReply;
  emit("submit-decision", finalReply);
}
</script>

<template>
  <div class="decision-card" :class="{ answered: submitted }">
    <div class="decision-header">
      <div class="decision-title-row">
        <span class="decision-badge">导演决策</span>
        <strong class="decision-title">{{ menu.title }}</strong>
      </div>
      <span class="mode-tag">{{ submitted ? "已回复" : menu.multi_select ? "可多选" : "单选" }}</span>
    </div>

    <div v-if="menu.gap_notice" class="gap-notice">
      <span class="gap-icon">⚠</span>
      <span>{{ menu.gap_notice }}</span>
    </div>

    <div class="option-list">
      <button
        v-for="(opt, idx) in menu.options"
        :key="opt.id"
        type="button"
        class="option-btn"
        :class="{ active: selectedIds.includes(opt.id) }"
        :disabled="disabled || submitted"
        @click="toggleOption(opt.id)"
      >
        <span class="opt-index">{{ selectedIds.includes(opt.id) ? "✓" : idx + 1 }}</span>
        <div class="opt-body">
          <div class="opt-top">
            <span class="opt-label">{{ opt.label }}</span>
            <span v-if="opt.badge || opt.recommended" class="opt-badge" :class="{ rec: opt.recommended }">
              {{ opt.badge || "推荐" }}
            </span>
          </div>
          <div v-if="opt.description" class="opt-desc">{{ opt.description }}</div>
        </div>
      </button>
    </div>

    <div v-if="menu.allow_custom !== false && !submitted" class="custom-row">
      <input
        v-model="customNote"
        type="text"
        class="custom-input"
        :disabled="disabled"
        placeholder="其他想法或补充要求（可选，如：再加点二次元音效 / 换男声）..."
        @keydown.enter.prevent="submitDecision"
      />
    </div>

    <div v-if="!submitted" class="decision-actions">
      <button type="button" class="btn-submit" :disabled="!canSubmit" @click="submitDecision">
        ✓ 确认选择并发送给 AI 导演
      </button>
    </div>
    <div v-else-if="submittedSummary" class="answered-tip">
      已发送决策：{{ submittedSummary }}
    </div>
  </div>
</template>

<style scoped>
.decision-card {
  margin-top: 8px;
  padding: 11px 13px;
  border-radius: var(--radius-md);
  background: rgba(15, 23, 42, 0.85);
  border: 1px solid rgba(168, 85, 247, 0.42);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.decision-card.answered {
  border-color: rgba(16, 185, 129, 0.35);
  opacity: 0.86;
}
.decision-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.decision-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.decision-badge {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 4px;
  background: rgba(168, 85, 247, 0.22);
  color: #d8b4fe;
}
.decision-title {
  font-size: 12.5px;
  color: var(--text-primary);
}
.mode-tag {
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.14);
  color: var(--text-secondary);
}
.gap-notice {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 7px 9px;
  border-radius: var(--radius-sm);
  background: rgba(245, 158, 11, 0.12);
  border: 1px solid rgba(245, 158, 11, 0.35);
  color: #fcd34d;
  font-size: 11.5px;
  line-height: 1.5;
}
.gap-icon {
  flex-shrink: 0;
}
.option-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.option-btn {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: rgba(30, 41, 59, 0.72);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}
.option-btn:hover:not(:disabled) {
  border-color: rgba(56, 189, 248, 0.65);
  background: rgba(30, 41, 59, 0.95);
}
.option-btn.active {
  border-color: var(--accent);
  background: rgba(56, 189, 248, 0.16);
}
.option-btn:disabled {
  cursor: default;
}
.opt-index {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
  background: rgba(148, 163, 184, 0.2);
  color: var(--text-secondary);
}
.option-btn.active .opt-index {
  background: var(--accent);
  color: #04131f;
}
.opt-body {
  flex: 1;
  min-width: 0;
}
.opt-top {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.opt-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-primary);
}
.opt-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.2);
  color: var(--text-secondary);
}
.opt-badge.rec {
  background: rgba(16, 185, 129, 0.22);
  color: #6ee7b7;
}
.opt-desc {
  margin-top: 3px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.45;
}
.custom-input {
  width: 100%;
  padding: 6px 9px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 11.5px;
}
.decision-actions {
  display: flex;
  justify-content: flex-end;
}
.btn-submit {
  padding: 6px 13px;
  border-radius: var(--radius-sm);
  border: none;
  background: linear-gradient(90deg, #38bdf8, #a855f7);
  color: #04131f;
  font-size: 11.5px;
  font-weight: 800;
  cursor: pointer;
}
.btn-submit:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.answered-tip {
  font-size: 11px;
  color: #6ee7b7;
  padding: 5px 8px;
  border-radius: var(--radius-sm);
  background: rgba(16, 185, 129, 0.1);
}
</style>
