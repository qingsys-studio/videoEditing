<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import type {
  DirectorChatMessage,
  EditBlueprint,
  FxStyleItem,
  MediaAssetItem,
} from "../services/apiClient";
import BlueprintApprovalCard from "./BlueprintApprovalCard.vue";
import ChatMessageBubble from "./chat/ChatMessageBubble.vue";
import DirectorWelcomeHero from "./chat/DirectorWelcomeHero.vue";
import MentionPopover, { type MentionCandidate } from "./chat/MentionPopover.vue";

const props = defineProps<{
  messages: DirectorChatMessage[];
  activeBlueprint: EditBlueprint | null;
  fxStyles: FxStyleItem[];
  mediaAssets: MediaAssetItem[];
  awaitingApproval: boolean;
  hasRenderedOutput?: boolean;
  sending: boolean;
  workspaceOpened: boolean;
  llmConfigured?: boolean;
}>();

const emit = defineEmits<{
  (e: "send", text: string): void;
  (e: "quick-start", prompt: string): void;
  (e: "open-settings"): void;
  (e: "open-assets"): void;
  (e: "stop-stream"): void;
  (e: "clear-chat"): void;
  (e: "confirm-proposal", proposalId: string): void;
  (e: "reject-proposal", proposalId: string): void;
  (e: "edit-resend", messageId: string, newText: string): void;
  (e: "save-blueprint", bp: EditBlueprint): void;
  (e: "approve-render", bp: EditBlueprint): void;
  (e: "rerender-shot", shotId: string): void;
}>();

const draft = ref("");
const feedEl = ref<HTMLElement | null>(null);
const inputEl = ref<HTMLTextAreaElement | null>(null);
const showMention = ref(false);
const mentionQuery = ref("");
const mentionStartIdx = ref(-1);
const manualBlueprintExpanded = ref(false);
let justPasted = false;

const showBlueprintCard = computed(
  () => Boolean(props.activeBlueprint) && (props.awaitingApproval || manualBlueprintExpanded.value)
);

watch(
  () => props.awaitingApproval,
  (waiting) => {
    if (!waiting) manualBlueprintExpanded.value = false;
  }
);

const quickPrompts = [
  "分析当前素材，为我规划一份 20 秒产品宣发方案",
  "把 @S01 改成二次元高能速度线风格并缩短到 2 秒",
  "列出当前可用特效风格，并推荐最适合这套素材的混搭方案",
  "确认当前分镜，帮我准备放行渲染",
];

const mentionCandidates = computed<MentionCandidate[]>(() => {
  const list: MentionCandidate[] = [];
  for (const sh of props.activeBlueprint?.assembly_plan?.shots || []) {
    if (sh.shot_id) {
      list.push({
        token: `@${sh.shot_id}`,
        label: sh.shot_id,
        kind: "shot",
        detail: `${sh.timeline_duration_sec || sh.duration_sec || 2}s · ${sh.motion_spec?.fx_style || "auto"}`,
      });
    }
  }
  for (const m of props.mediaAssets || []) {
    list.push({
      token: `@${m.filename}`,
      label: m.filename,
      kind: "media",
      detail: m.semantic_description || `${m.width || 0}x${m.height || 0}`,
    });
  }
  for (const fx of props.fxStyles || []) {
    list.push({
      token: `@${fx.id}`,
      label: fx.display_name,
      kind: "fx_style",
      detail: fx.summary,
    });
  }
  return list;
});

function scrollToBottom() {
  nextTick(() => {
    if (feedEl.value) feedEl.value.scrollTop = feedEl.value.scrollHeight;
  });
}

watch(() => props.messages.length, scrollToBottom);
watch(() => props.messages[props.messages.length - 1]?.content, scrollToBottom);
watch(() => props.awaitingApproval, scrollToBottom);

function onPaste() {
  // 保护粘贴逻辑：粘贴含 @ 的邮箱/路径文本时不误触发候选弹窗
  justPasted = true;
  showMention.value = false;
  setTimeout(() => {
    justPasted = false;
  }, 50);
}

function onInput() {
  if (justPasted || !inputEl.value) return;
  const cursor = inputEl.value.selectionStart ?? draft.value.length;
  const before = draft.value.slice(0, cursor);
  const m = before.match(/(?:^|[\s，。；！？(（])@([A-Za-z0-9_.\-\u4e00-\u9fff]*)$/);
  if (m) {
    mentionQuery.value = m[1] || "";
    mentionStartIdx.value = cursor - m[1].length - 1;
    showMention.value = true;
  } else {
    showMention.value = false;
  }
}

function selectMention(token: string) {
  if (!inputEl.value || mentionStartIdx.value < 0) {
    draft.value += `${token} `;
    showMention.value = false;
    return;
  }
  const cursor = inputEl.value.selectionStart ?? draft.value.length;
  const prefix = draft.value.slice(0, mentionStartIdx.value);
  const suffix = draft.value.slice(cursor);
  draft.value = `${prefix}${token} ${suffix}`;
  showMention.value = false;
  nextTick(() => inputEl.value?.focus());
}

function submit(text?: string) {
  const content = (text ?? draft.value).trim();
  if (!content || props.sending || !props.workspaceOpened) return;
  showMention.value = false;
  if (text === undefined) draft.value = "";
  emit("send", content);
}
</script>

<template>
  <main class="chat-pane">
    <div v-if="workspaceOpened && messages.length > 0" class="quick-bar">
      <span class="chat-bar-title">🎬 AI 导演对话</span>
      <button
        type="button"
        class="btn-clear-chat"
        :disabled="sending"
        @click="emit('clear-chat')"
      >
        清空对话
      </button>
    </div>

    <div ref="feedEl" class="chat-feed">
      <DirectorWelcomeHero
        v-if="!workspaceOpened || messages.length === 0"
        :workspace-opened="workspaceOpened"
        :llm-configured="Boolean(llmConfigured)"
        :sending="sending"
        @quick-start="emit('quick-start', $event)"
        @send="submit($event)"
        @open-settings="emit('open-settings')"
        @open-assets="emit('open-assets')"
      />

      <ChatMessageBubble
        v-for="msg in messages"
        :key="msg.id"
        :message="msg"
        :disabled="sending"
        @confirm-proposal="(id) => emit('confirm-proposal', id)"
        @reject-proposal="(id) => emit('reject-proposal', id)"
        @submit-decision="(txt) => emit('send', txt)"
        @edit-resend="(id, txt) => emit('edit-resend', id, txt)"
      />

      <!-- 审批卡片门控：仅 WAITING_APPROVAL 自动展开，其他状态默认收起为轻量折叠条 -->
      <div
        v-if="activeBlueprint && !awaitingApproval && !manualBlueprintExpanded"
        class="blueprint-collapsed-bar"
      >
        <span>
          📋 当前分镜蓝图（{{ activeBlueprint.assembly_plan?.shots?.length || 0 }} 镜）已收起
        </span>
        <button type="button" class="btn-expand-bp" @click="manualBlueprintExpanded = true">
          展开查看 / 单镜微调
        </button>
      </div>

      <BlueprintApprovalCard
        v-if="showBlueprintCard && activeBlueprint"
        :blueprint="activeBlueprint"
        :fx-styles="fxStyles"
        :can-approve="awaitingApproval"
        :can-rerender-shot="Boolean(hasRenderedOutput)"
        :busy="sending"
        @save-blueprint="(bp: EditBlueprint) => emit('save-blueprint', bp)"
        @approve-render="(bp: EditBlueprint) => emit('approve-render', bp)"
        @rerender-shot="(sid: string) => emit('rerender-shot', sid)"
      />
    </div>

    <div class="composer">
      <MentionPopover
        :visible="showMention"
        :query="mentionQuery"
        :candidates="mentionCandidates"
        @select="selectMention"
        @close="showMention = false"
      />
      <textarea
        ref="inputEl"
        v-model="draft"
        rows="2"
        :disabled="!workspaceOpened"
        placeholder="直接说出你想拍的视频主题、风格或修改要求（输入 @ 可点名镜头，Ctrl+Enter 发送）..."
        @paste="onPaste"
        @input="onInput"
        @keydown.esc="showMention = false"
        @keydown.ctrl.enter.prevent="submit()"
      />
      <button
        v-if="sending"
        type="button"
        class="btn-stop"
        @click="emit('stop-stream')"
      >
        ■ 停止生成
      </button>
      <button
        v-else
        type="button"
        class="btn-send"
        :disabled="!workspaceOpened || !draft.trim()"
        @click="submit()"
      >
        发送
      </button>
    </div>
  </main>
</template>

<style scoped>
.chat-pane {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
  background: var(--bg-canvas);
}

.quick-bar {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: rgba(17, 23, 35, 0.7);
}

.quick-chips {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow-x: auto;
  overflow-y: hidden;
  flex: 1;
  min-width: 0;
  padding: 2px 12px 4px 0;
  mask-image: linear-gradient(to right, #000 92%, transparent 100%);
  -webkit-mask-image: linear-gradient(to right, #000 92%, transparent 100%);
}

.chip {
  flex-shrink: 0;
  max-width: 196px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
}
.chip:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--text-primary);
}

.btn-clear-chat {
  flex-shrink: 0;
  font-size: 11px;
  padding: 5px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid rgba(239, 68, 68, 0.35);
  background: rgba(239, 68, 68, 0.08);
  color: #fca5a5;
  cursor: pointer;
}

.chat-feed {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.welcome-empty {
  margin: auto;
  text-align: center;
  max-width: 440px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.welcome-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 8px;
}
.welcome-sub {
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-muted);
}

.composer {
  flex-shrink: 0;
  position: relative;
  display: flex;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-panel);
}

.composer textarea {
  flex: 1;
  resize: none;
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.5;
}
.composer textarea:focus {
  outline: none;
  border-color: var(--accent);
}

.btn-send {
  width: 86px;
  border-radius: var(--radius-md);
  border: none;
  background: var(--accent);
  color: #04131f;
  font-weight: 700;
  font-size: 13px;
  cursor: pointer;
}
.btn-send:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.btn-stop {
  width: 96px;
  border-radius: var(--radius-md);
  border: none;
  background: var(--danger);
  color: #fff;
  font-weight: 700;
  font-size: 12px;
  cursor: pointer;
}

.blueprint-collapsed-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  background: rgba(22, 31, 46, 0.72);
  border: 1px dashed var(--border-subtle);
  font-size: 12px;
  color: var(--text-secondary);
}

.btn-expand-bp {
  padding: 4px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 11px;
  font-weight: 600;
}
</style>
