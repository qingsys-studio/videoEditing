<script setup lang="ts">
import { computed, ref } from "vue";
import type { DirectorChatMessage } from "../../services/apiClient";
import { renderSafeMarkdown } from "../../utils/markdown";
import ActionProposalCard from "./ActionProposalCard.vue";
import DecisionMenuCard from "./DecisionMenuCard.vue";

const props = defineProps<{
  message: DirectorChatMessage;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  (e: "confirm-proposal", proposalId: string): void;
  (e: "reject-proposal", proposalId: string): void;
  (e: "submit-decision", replyText: string): void;
  (e: "edit-resend", messageId: string, newText: string): void;
}>();

const copied = ref(false);
const editing = ref(false);
const editDraft = ref("");

const renderedMarkdown = computed(() => renderSafeMarkdown(props.message.content || ""));

async function copyText() {
  try {
    await navigator.clipboard.writeText(props.message.content || "");
    copied.value = true;
    setTimeout(() => {
      copied.value = false;
    }, 1500);
  } catch {
    // 忽略无剪贴板权限环境
  }
}

function beginEdit() {
  editDraft.value = props.message.content || "";
  editing.value = true;
}

function submitEdit() {
  const txt = editDraft.value.trim();
  if (!txt) return;
  editing.value = false;
  emit("edit-resend", props.message.id, txt);
}
</script>

<template>
  <div class="msg-row" :class="message.role">
    <div class="msg-bubble">
      <div class="msg-meta">
        <span class="role-label">{{ message.role === "user" ? "你" : "AI 导演秘书" }}</span>
        <div class="meta-right">
          <span v-if="message.tool_status" class="tool-badge">{{ message.tool_status }}</span>
          <span class="ts">{{ (message.timestamp || "").slice(11, 19) }}</span>
          <div v-if="!message.streaming" class="hover-actions">
            <button type="button" class="mini-btn" @click="copyText">
              {{ copied ? "已复制" : "复制" }}
            </button>
            <button
              v-if="message.role === 'user' && !disabled"
              type="button"
              class="mini-btn"
              @click="beginEdit"
            >
              编辑重发
            </button>
          </div>
        </div>
      </div>

      <!-- 第一段：可折叠实时流式思考过程 -->
      <details v-if="message.reasoning_text" class="reasoning-box" :open="Boolean(message.streaming)">
        <summary>{{ message.streaming ? "正在深度思考..." : "查看思考过程" }}</summary>
        <pre class="reasoning-text">{{ message.reasoning_text }}</pre>
      </details>

      <!-- 用户内联编辑模式 -->
      <div v-if="editing" class="inline-edit-box">
        <textarea v-model="editDraft" rows="3" class="inline-textarea" />
        <div class="inline-edit-actions">
          <button type="button" class="btn-save-edit" @click="submitEdit">截断并重发</button>
          <button type="button" class="btn-cancel-edit" @click="editing = false">取消</button>
        </div>
      </div>

      <!-- 第二段：正文内容（AI 回复使用安全 Markdown 渲染，用户输入保持纯文本） -->
      <div v-else-if="message.role === 'assistant'" class="msg-content md-body">
        <div v-html="renderedMarkdown" />
        <span v-if="message.streaming" class="stream-cursor">▍</span>
      </div>
      <div v-else class="msg-content">
        {{ message.content }}
      </div>

      <!-- 导演交互决策菜单卡片 -->
      <div v-if="message.decision_menus?.length" class="proposals-wrap">
        <DecisionMenuCard
          v-for="menu in message.decision_menus"
          :key="menu.decision_id"
          :menu="menu"
          :disabled="disabled"
          @submit-decision="(txt) => emit('submit-decision', txt)"
        />
      </div>

      <!-- 关联的结构化提案门控卡片 -->
      <div v-if="message.proposals?.length" class="proposals-wrap">
        <ActionProposalCard
          v-for="prop in message.proposals"
          :key="prop.proposal_id"
          :proposal="prop"
          @confirm="(id) => emit('confirm-proposal', id)"
          @reject="(id) => emit('reject-proposal', id)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.msg-row {
  display: flex;
}
.msg-row.user {
  justify-content: flex-end;
}

.msg-bubble {
  max-width: 88%;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
}

.msg-row.user .msg-bubble {
  background: rgba(56, 189, 248, 0.14);
  border-color: rgba(56, 189, 248, 0.35);
}

.msg-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 5px;
}

.meta-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.tool-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(56, 189, 248, 0.16);
  color: var(--accent);
}

.hover-actions {
  display: flex;
  gap: 4px;
  opacity: 0.45;
  transition: opacity 0.15s;
}
.msg-bubble:hover .hover-actions {
  opacity: 1;
}

.mini-btn {
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-secondary);
  border-radius: 4px;
  padding: 1px 6px;
  font-size: 10px;
  cursor: pointer;
}
.mini-btn:hover {
  border-color: var(--accent);
  color: var(--text-primary);
}

.reasoning-box {
  margin-bottom: 8px;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: rgba(15, 23, 42, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.22);
  font-size: 12px;
}
.reasoning-box summary {
  cursor: pointer;
  color: var(--text-muted);
  font-size: 11px;
  user-select: none;
}
.reasoning-text {
  margin: 6px 0 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--font-mono);
  font-size: 11px;
  line-height: 1.5;
  color: var(--text-secondary);
  max-height: 200px;
  overflow-y: auto;
}

.msg-content {
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.65;
  color: var(--text-primary);
}

.msg-content.md-body {
  white-space: normal;
}

.md-body :deep(.md-p) {
  margin: 0 0 8px;
}
.md-body :deep(.md-p:last-child) {
  margin-bottom: 0;
}
.md-body :deep(.md-h) {
  margin: 10px 0 6px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.4;
}
.md-body :deep(.md-h1) { font-size: 15px; }
.md-body :deep(.md-h2) { font-size: 14px; }
.md-body :deep(.md-h3),
.md-body :deep(.md-h4) { font-size: 13px; color: var(--accent); }
.md-body :deep(.md-list) {
  margin: 4px 0 8px;
  padding-left: 20px;
}
.md-body :deep(.md-list li) {
  margin: 3px 0;
}
.md-body :deep(.md-inline-code) {
  font-family: var(--font-mono);
  font-size: 11.5px;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(15, 23, 42, 0.78);
  border: 1px solid rgba(148, 163, 184, 0.22);
  color: #7dd3fc;
}
.md-body :deep(.md-code-wrap) {
  margin: 8px 0;
  border-radius: var(--radius-sm);
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  background: rgba(10, 15, 26, 0.9);
}
.md-body :deep(.md-code-lang) {
  padding: 3px 10px;
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--text-muted);
  border-bottom: 1px solid var(--border-subtle);
}
.md-body :deep(.md-code-block) {
  margin: 0;
  padding: 8px 10px;
  overflow-x: auto;
  font-family: var(--font-mono);
  font-size: 11.5px;
  line-height: 1.5;
  color: #e2e8f0;
}

.stream-cursor {
  display: inline-block;
  margin-left: 2px;
  color: var(--accent);
  animation: blink 0.9s steps(2, start) infinite;
}

@keyframes blink {
  to {
    visibility: hidden;
  }
}

.inline-edit-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.inline-textarea {
  width: 100%;
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  padding: 6px 8px;
  font-size: 12px;
  resize: vertical;
}
.inline-edit-actions {
  display: flex;
  gap: 6px;
  justify-content: flex-end;
}
.btn-save-edit {
  padding: 4px 10px;
  border: none;
  border-radius: var(--radius-sm);
  background: var(--accent);
  color: #04131f;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}
.btn-cancel-edit {
  padding: 4px 8px;
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-secondary);
  border-radius: var(--radius-sm);
  font-size: 11px;
  cursor: pointer;
}

.proposals-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
</style>
