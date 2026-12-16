<script setup lang="ts">
import { ref, nextTick, watch } from "vue";
import type { DirectorChatMessage, EditBlueprint, FxStyleItem } from "../api/studio";
import BlueprintApprovalCard from "./BlueprintApprovalCard.vue";

const props = defineProps<{
  messages: DirectorChatMessage[];
  activeBlueprint: EditBlueprint | null;
  fxStyles: FxStyleItem[];
  awaitingApproval: boolean;
  sending: boolean;
  workspaceOpened: boolean;
}>();

const emit = defineEmits<{
  (e: "send", text: string): void;
  (e: "save-blueprint", bp: EditBlueprint): void;
  (e: "approve-render", bp: EditBlueprint): void;
  (e: "rerender-shot", shotId: string): void;
}>();

const inputText = ref("");
const feedRef = ref<HTMLElement | null>(null);

const quickPrompts = [
  "分析素材并生成 20 秒硬核产品宣发分镜",
  "把第 2 镜换成精密工业 CAD 蓝图风，缩短到 2.2 秒",
  "把第 3 镜换成二次元速度线冲击风",
  "确认分镜并开始渲染",
];

watch(
  () => props.messages.length,
  async () => {
    await nextTick();
    if (feedRef.value) {
      feedRef.value.scrollTop = feedRef.value.scrollHeight;
    }
  }
);

function handleSend(overrideText?: string) {
  const txt = (overrideText ?? inputText.value).trim();
  if (!txt || props.sending) return;
  emit("send", txt);
  if (!overrideText) inputText.value = "";
}
</script>

<template>
  <main class="chat-pane">
    <div class="quick-bar">
      <button
        v-for="q in quickPrompts"
        :key="q"
        class="capsule"
        :disabled="!workspaceOpened || sending"
        @click="handleSend(q)"
      >
        {{ q }}
      </button>
    </div>

    <div ref="feedRef" class="chat-feed">
      <div v-if="!workspaceOpened" class="welcome-card">
        <h3>欢迎使用 ClipForge Studio</h3>
        <p>
          请先在左侧选择或新建工作空间，并指定素材目录（media）与可选的项目背景文档。
          配置完成后即可直接在此用自然语言指挥 AI 导演规划分镜、混搭 3D 特效并一键渲染成片。
        </p>
      </div>

      <div v-else-if="!messages.length" class="welcome-card">
        <h3>AI 导演对话中枢</h3>
        <p>
          工作空间已就绪！直接告诉我你想创作的视频方向（如“用二次元和科技遥测混搭做一个 20 秒产品宣发片”），
          AI 导演将自动识别意图、规划分镜并在对话中弹出可编辑审批卡片。
        </p>
      </div>

      <div
        v-for="msg in messages"
        :key="msg.id"
        class="msg-bubble"
        :class="msg.role"
      >
        <div class="msg-role">
          <span>{{ msg.role === "user" ? "制片人 (你)" : "AI 导演引擎" }}</span>
          <span class="msg-time">{{ msg.timestamp?.slice(11, 19) || "" }}</span>
        </div>

        <details v-if="msg.reasoning_text" class="thinking-collapse">
          <summary>查看思考过程（{{ msg.reasoning_text.length }} 字）</summary>
          <pre class="thinking-body">{{ msg.reasoning_text }}</pre>
        </details>

        <div class="msg-text">{{ msg.content }}</div>

        <BlueprintApprovalCard
          v-if="msg.blueprint_card"
          :blueprint="msg.blueprint_card"
          :fx-styles="fxStyles"
          :can-approve="awaitingApproval"
          :busy="sending"
          @save-blueprint="emit('save-blueprint', $event)"
          @approve-render="emit('approve-render', $event)"
          @rerender-shot="emit('rerender-shot', $event)"
        />
      </div>

      <!-- 若当前工作区已有待审批蓝图但对话历史为空，也直接内嵌展示 -->
      <div v-if="awaitingApproval && activeBlueprint && !messages.some((m) => m.blueprint_card)" class="msg-bubble assistant">
        <div class="msg-role">
          <span>AI 导演引擎</span>
          <span class="msg-time">WAITING_APPROVAL</span>
        </div>
        <div class="msg-text">当前工作空间存在待确认的分镜蓝图，你可以直接微调并放行渲染：</div>
        <BlueprintApprovalCard
          :blueprint="activeBlueprint"
          :fx-styles="fxStyles"
          :can-approve="awaitingApproval"
          :busy="sending"
          @save-blueprint="emit('save-blueprint', $event)"
          @approve-render="emit('approve-render', $event)"
          @rerender-shot="emit('rerender-shot', $event)"
        />
      </div>
    </div>

    <div class="composer">
      <textarea
        v-model="inputText"
        rows="2"
        :disabled="!workspaceOpened || sending"
        placeholder="输入导演指令，例如：用科技遥测风做一条 20 秒产品宣发片，突出 60 FPS 实时渲染（Enter 发送，Shift+Enter 换行）"
        @keydown.enter.exact.prevent="handleSend()"
      />
      <button
        class="btn-send"
        :disabled="!workspaceOpened || sending || !inputText.trim()"
        @click="handleSend()"
      >
        {{ sending ? "处理中..." : "发送指令" }}
      </button>
    </div>
  </main>
</template>

<style scoped>
.chat-pane {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg-canvas);
  overflow: hidden;
}

.quick-bar {
  padding: 10px 16px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--border-subtle);
  background: rgba(17, 23, 35, 0.72);
}

.capsule {
  font-size: 11px;
  color: var(--text-secondary);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 999px;
  padding: 5px 11px;
  transition: border-color 0.15s, color 0.15s;
}

.capsule:hover:not(:disabled) {
  color: var(--accent);
  border-color: var(--border-strong);
}

.capsule:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.chat-feed {
  flex: 1;
  overflow-y: auto;
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.welcome-card {
  margin: auto 0;
  padding: 24px;
  border-radius: var(--radius-lg);
  background: radial-gradient(circle at top left, rgba(56, 189, 248, 0.12), var(--bg-panel));
  border: 1px solid var(--border-subtle);
}

.welcome-card h3 {
  margin: 0 0 8px;
  font-size: 16px;
  color: var(--text-primary);
}

.welcome-card p {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.65;
}

.msg-bubble {
  border-radius: var(--radius-md);
  padding: 12px 14px;
  border: 1px solid var(--border-subtle);
  max-width: 96%;
}

.msg-bubble.user {
  align-self: flex-end;
  background: rgba(56, 189, 248, 0.12);
  border-color: rgba(56, 189, 248, 0.3);
}

.msg-bubble.assistant {
  align-self: flex-start;
  width: 100%;
  background: var(--bg-panel);
}

.msg-role {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 6px;
}

.msg-text {
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.thinking-collapse {
  margin-bottom: 8px;
  background: rgba(15, 23, 42, 0.7);
  border: 1px solid rgba(148, 163, 184, 0.2);
  border-radius: var(--radius-sm);
  padding: 6px 10px;
}

.thinking-collapse summary {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
}

.thinking-body {
  margin: 8px 0 2px;
  padding-top: 6px;
  border-top: 1px dashed rgba(148, 163, 184, 0.2);
  font-family: var(--font-sans);
  font-size: 11px;
  line-height: 1.55;
  color: var(--text-muted);
  white-space: pre-wrap;
  word-break: break-word;
}

.composer {
  padding: 12px 16px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-panel);
  display: flex;
  gap: 10px;
  align-items: flex-end;
}

.composer textarea {
  flex: 1;
  resize: none;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.45;
  outline: none;
}

.composer textarea:focus {
  border-color: var(--border-strong);
}

.btn-send {
  height: 44px;
  padding: 0 18px;
  border-radius: var(--radius-md);
  border: none;
  background: var(--accent);
  color: #081221;
  font-weight: 700;
  font-size: 13px;
}

.btn-send:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
