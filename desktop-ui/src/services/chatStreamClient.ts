/**
 * AI 导演流式对话客户端：基于 fetch + ReadableStream 解析 SSE 事件，
 * 集成浏览器 AbortController 与后端 POST /api/chat/abort 实现毫秒级停生成。
 */

import {
  resolveApiUrl,
  studioApi,
  type ActionProposalItem,
  type DecisionMenuItem,
  type DirectorChatMessage,
} from "./apiClient";

export interface ChatStreamCallbacks {
  onStreamMeta?: (meta: { stream_id: string; user_message?: DirectorChatMessage }) => void;
  onThinkingDelta?: (text: string) => void;
  onContentDelta?: (text: string) => void;
  onToolStatus?: (info: { tool: string; status: string }) => void;
  onProposal?: (proposal: ActionProposalItem) => void;
  onDecisionMenu?: (menu: DecisionMenuItem) => void;
  onDone?: (payload: { stream_id: string; message?: DirectorChatMessage }) => void;
  onAborted?: (payload: { stream_id: string; message?: string }) => void;
  onError?: (errorMsg: string) => void;
}

export interface ChatStreamHandle {
  streamId: string;
  abort: () => Promise<void>;
  finished: Promise<void>;
}

export function startChatStream(message: string, callbacks: ChatStreamCallbacks): ChatStreamHandle {
  const controller = new AbortController();
  let activeStreamId = `stm-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;

  const dispatchEvent = (eventName: string, rawData: string) => {
    let data: any = {};
    try {
      data = rawData ? JSON.parse(rawData) : {};
    } catch {
      return;
    }
    if (eventName === "stream_meta") {
      if (data.stream_id) activeStreamId = String(data.stream_id);
      callbacks.onStreamMeta?.(data);
    } else if (eventName === "thinking_delta" && data.text) {
      callbacks.onThinkingDelta?.(String(data.text));
    } else if (eventName === "content_delta" && data.text) {
      callbacks.onContentDelta?.(String(data.text));
    } else if (eventName === "tool_status") {
      callbacks.onToolStatus?.(data);
    } else if (eventName === "proposal") {
      callbacks.onProposal?.(data as ActionProposalItem);
    } else if (eventName === "decision_menu") {
      callbacks.onDecisionMenu?.(data as DecisionMenuItem);
    } else if (eventName === "done") {
      callbacks.onDone?.(data);
    } else if (eventName === "aborted") {
      callbacks.onAborted?.(data);
    } else if (eventName === "error") {
      callbacks.onError?.(String(data.error || "流式对话失败"));
    }
  };

  const finished = (async () => {
    try {
      const resp = await fetch(resolveApiUrl("/api/chat/stream"), {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ message, stream_id: activeStreamId }),
        signal: controller.signal,
      });
      if (!resp.ok || !resp.body) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData?.error || `HTTP ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let sepIdx = buffer.indexOf("\n\n");
        while (sepIdx !== -1) {
          const block = buffer.slice(0, sepIdx);
          buffer = buffer.slice(sepIdx + 2);
          let evName = "message";
          const dataLines: string[] = [];
          for (const rawLine of block.split(/\r?\n/)) {
            if (rawLine.startsWith("event:")) evName = rawLine.slice(6).trim();
            else if (rawLine.startsWith("data:")) dataLines.push(rawLine.slice(5).trim());
          }
          if (dataLines.length) {
            dispatchEvent(evName, dataLines.join("\n"));
          }
          sepIdx = buffer.indexOf("\n\n");
        }
      }
    } catch (err) {
      if ((err as Error)?.name === "AbortError") {
        callbacks.onAborted?.({ stream_id: activeStreamId, message: "已停止生成" });
      } else {
        callbacks.onError?.((err as Error)?.message || "流式连接异常");
      }
    }
  })();

  return {
    get streamId() {
      return activeStreamId;
    },
    abort: async () => {
      controller.abort();
      try {
        await studioApi.abortChat(activeStreamId);
      } catch {
        // 忽略后端已释放的流
      }
    },
    finished,
  };
}
