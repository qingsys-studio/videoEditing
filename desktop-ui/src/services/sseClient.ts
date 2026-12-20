/**
 * 前端统一 SSE 订阅客户端（携带 run_id 与 state_rev 事件透传）。
 */

import { resolveApiUrl, type PipelineStateSummary } from "./apiClient";

export interface SseSubscriptionHandlers {
  onConnected?: (data: { opened: boolean; pipeline_running: boolean; run_id?: string; state_rev?: number }) => void;
  onPipelineState?: (state: PipelineStateSummary) => void;
  onStageProgress?: (progress: { message?: string; sub_current?: number; sub_total?: number }) => void;
  onWorkspaceUpdated?: (meta: { workspace_root?: string; run_id?: string; state_rev?: number }) => void;
  onSkillsUpdated?: () => void;
  onLog?: (log: { timestamp?: string; level: string; message: string }) => void;
}

export function subscribeStudioEvents(handlers: SseSubscriptionHandlers): EventSource {
  const es = new EventSource(resolveApiUrl("/api/pipeline/events"));

  const bindJson = <T>(eventName: string, fn?: (payload: T) => void) => {
    if (!fn) return;
    es.addEventListener(eventName, (ev: MessageEvent) => {
      try {
        fn(JSON.parse(ev.data) as T);
      } catch {
        // 忽略非 JSON 心跳帧
      }
    });
  };

  bindJson("connected", handlers.onConnected);
  bindJson("pipeline_state", handlers.onPipelineState);
  bindJson("stage_progress", handlers.onStageProgress);
  bindJson("workspace_updated", handlers.onWorkspaceUpdated);
  bindJson("skills_updated", handlers.onSkillsUpdated);
  bindJson("log", handlers.onLog);

  return es;
}
