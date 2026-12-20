/**
 * 导演流式对话与提案状态模块（ChatStore）：
 * 管理 SSE 流式生成、毫秒级中止、提案确认/拒绝与历史消息编辑重发。
 */

import { ref, type Ref } from "vue";
import {
  studioApi,
  type ActionProposalItem,
  type DecisionMenuItem,
  type DirectorChatMessage,
  type WorkspaceSnapshot,
} from "../services/apiClient";
import { startChatStream, type ChatStreamHandle } from "../services/chatStreamClient";

export interface ChatStoreDeps {
  workspace: Ref<WorkspaceSnapshot | null>;
  showToast: (msg: string) => void;
  applyWorkspaceSnapshot: (
    fresh: WorkspaceSnapshot,
    options?: { keepLocalChat?: boolean; force?: boolean }
  ) => void;
}

export function createChatStore(deps: ChatStoreDeps) {
  const chatSending = ref(false);
  let activeStreamHandle: ChatStreamHandle | null = null;

  async function sendChat(text: string) {
    if (!deps.workspace.value || chatSending.value) return;
    chatSending.value = true;

    const userMsg: DirectorChatMessage = {
      id: `opt-u-${Date.now()}`,
      role: "user",
      content: text,
      timestamp: new Date().toISOString(),
    };
    const draftAssistantId = `opt-a-${Date.now()}`;
    const draftAssistant: DirectorChatMessage = {
      id: draftAssistantId,
      role: "assistant",
      content: "",
      reasoning_text: "",
      proposals: [],
      decision_menus: [],
      streaming: true,
      timestamp: new Date().toISOString(),
    };
    deps.workspace.value = {
      ...deps.workspace.value,
      chat_history: [...(deps.workspace.value.chat_history || []), userMsg, draftAssistant],
    };

    const patchDraft = (updater: (m: DirectorChatMessage) => DirectorChatMessage) => {
      if (!deps.workspace.value) return;
      deps.workspace.value = {
        ...deps.workspace.value,
        chat_history: (deps.workspace.value.chat_history || []).map((m) =>
          m.id === draftAssistantId ? updater({ ...m }) : m
        ),
      };
    };

    activeStreamHandle = startChatStream(text, {
      onStreamMeta: (meta) => {
        if (meta.user_message && deps.workspace.value) {
          deps.workspace.value = {
            ...deps.workspace.value,
            chat_history: (deps.workspace.value.chat_history || []).map((m) =>
              m.id === userMsg.id ? meta.user_message! : m
            ),
          };
        }
      },
      onThinkingDelta: (delta) => {
        patchDraft((m) => ({ ...m, reasoning_text: (m.reasoning_text || "") + delta }));
      },
      onContentDelta: (delta) => {
        patchDraft((m) => ({ ...m, content: (m.content || "") + delta }));
      },
      onToolStatus: (info) => {
        const labels: Record<string, string> = {
          inspect_media_assets: "盘点工作区素材...",
          inspect_creative_assets: "盘点范式/字幕/曲库/配音...",
          inspect_current_blueprint: "读取当前分镜蓝图...",
          list_available_styles: "查阅风格库...",
          ask_user_decision: "整理导演决策菜单...",
          propose_plan: "生成全要素创作提案...",
        };
        const label = info.status === "running" ? labels[info.tool] || `调用 ${info.tool}...` : "";
        patchDraft((m) => ({ ...m, tool_status: label }));
      },
      onProposal: (prop: ActionProposalItem) => {
        patchDraft((m) => ({ ...m, proposals: [...(m.proposals || []), prop] }));
      },
      onDecisionMenu: (menu: DecisionMenuItem) => {
        patchDraft((m) => ({ ...m, decision_menus: [...(m.decision_menus || []), menu] }));
      },
      onDone: (payload) => {
        if (payload.message) {
          patchDraft(() => ({ ...payload.message!, streaming: false, tool_status: "" }));
        } else {
          patchDraft((m) => ({ ...m, streaming: false, tool_status: "" }));
        }
      },
      onAborted: () => {
        patchDraft((m) => ({
          ...m,
          streaming: false,
          tool_status: "",
          content: m.content ? `${m.content}\n\n*(已停止生成)*` : "*(已停止生成)*",
        }));
      },
      onError: (errMsg) => {
        patchDraft((m) => ({
          ...m,
          streaming: false,
          tool_status: "",
          content: m.content || `AI 导演模型调用失败：${errMsg}`,
        }));
        deps.showToast(`对话失败：${errMsg}`);
      },
    });

    try {
      await activeStreamHandle.finished;
    } finally {
      activeStreamHandle = null;
      chatSending.value = false;
    }
  }

  async function stopChatStream() {
    if (activeStreamHandle) {
      await activeStreamHandle.abort();
      deps.showToast("已停止生成");
    }
  }

  async function confirmProposal(proposalId: string) {
    try {
      const res = await studioApi.confirmProposal(proposalId);
      deps.applyWorkspaceSnapshot(res.workspace, { force: true });
      if (res.ok) deps.showToast("提案已确认并派发执行");
      else deps.showToast(res.error || "提案执行失败");
    } catch (err) {
      deps.showToast(`确认提案失败：${(err as Error).message}`);
    }
  }

  async function rejectProposal(proposalId: string) {
    try {
      const res = await studioApi.rejectProposal(proposalId);
      deps.applyWorkspaceSnapshot(res.workspace, { force: true });
      deps.showToast("已取消该提案");
    } catch (err) {
      deps.showToast(`取消提案失败：${(err as Error).message}`);
    }
  }

  async function editAndResendMessage(messageId: string, newText: string) {
    if (chatSending.value) return;
    try {
      const res = await studioApi.truncateChat(messageId);
      deps.applyWorkspaceSnapshot(res.workspace, { force: true });
      await sendChat(newText);
    } catch (err) {
      deps.showToast(`编辑重发失败：${(err as Error).message}`);
    }
  }

  async function clearChat() {
    try {
      const res = await studioApi.clearChat();
      deps.applyWorkspaceSnapshot(res.workspace, { force: true });
      deps.showToast("对话记录已清空");
    } catch (err) {
      deps.showToast(`清空失败：${(err as Error).message}`);
    }
  }

  return {
    chatSending,
    sendChat,
    stopChatStream,
    confirmProposal,
    rejectProposal,
    editAndResendMessage,
    clearChat,
  };
}
