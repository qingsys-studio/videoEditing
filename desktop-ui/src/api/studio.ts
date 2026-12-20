/**
 * Video Editing Studio 本地 API & SSE 强类型客户端。
 */

export interface HealthInfo {
  ok: boolean;
  version: string;
  python: string;
  ffmpeg_ready: boolean;
  ffprobe_ready: boolean;
  motion_studio_ready: boolean;
  llm_configured: boolean;
  llm_model: string;
  enable_thinking?: boolean;
  reasoning_effort?: string;
  active_workspace: string;
  pipeline_running: boolean;
}

export interface MediaAssetItem {
  category: "image" | "video";
  filename: string;
  relative_path: string;
  absolute_path: string;
  width?: number | null;
  height?: number | null;
  orientation?: string;
  semantic_description?: string;
  description_source?: string;
  has_real_description?: boolean;
  preview_url: string;
}

export interface PipelineStageSummary {
  name: string;
  status: string;
  duration_ms: number | null;
  summary: string;
}

export interface PipelineStateSummary {
  run_id?: string;
  state_rev?: number;
  production_id: string;
  style_id: string;
  workspace_root: string;
  status: string;
  current_stage: string | null;
  awaiting_approval_stage: string | null;
  progress: {
    completed: number;
    total: number;
    percent: number;
  };
  stages: PipelineStageSummary[];
  last_error?: {
    stage?: string;
    error_type?: string;
    summary?: string;
    message?: string;
    traceback?: string;
  } | null;
}

export interface BlueprintBeat {
  beat_id: string;
  role?: string;
  duration_sec?: number;
  visual_metaphor?: string;
  color_theme?: string;
  lookdev_preset?: string;
  narration_text?: string;
}

export interface BlueprintShot {
  shot_id: string;
  beat_id: string;
  shot_kind?: string;
  duration_sec?: number;
  timeline_duration_sec?: number;
  transition?: string;
  source_asset?: string;
  motion_spec?: {
    template_id?: string;
    fx_style?: string;
    stage_container?: string;
    camera_rig?: string;
    lookdev_preset?: string;
    visual_metaphor?: string;
    props?: Record<string, unknown>;
  };
}

export interface EditBlueprint {
  version?: number;
  production_id?: string;
  style?: Record<string, unknown>;
  style_reasoning?: string;
  beats?: BlueprintBeat[];
  assembly_plan?: {
    shots?: BlueprintShot[];
  };
  [key: string]: unknown;
}

export interface FinalArtifactInfo {
  path: string;
  filename: string;
  size_bytes: number;
  stream_url: string;
  gate_verdict: string;
  gate_checks: Record<string, string>;
  duration_sec?: string | number | null;
}

export interface ActionProposalItem {
  proposal_id: string;
  tool_name: string;
  title: string;
  summary: string;
  params: Record<string, unknown>;
  status: "PENDING" | "CONFIRMED" | "REJECTED" | "EXPIRED" | "FAILED";
  bound_run_id?: string;
  bound_state_rev?: number;
  created_at?: string;
  updated_at?: string;
  result_message?: string;
}

export interface DecisionMenuOption {
  id: string;
  label: string;
  description?: string;
  badge?: string;
  recommended?: boolean;
}

export interface DecisionMenuItem {
  decision_id: string;
  title: string;
  gap_notice?: string;
  multi_select?: boolean;
  allow_custom?: boolean;
  options: DecisionMenuOption[];
  status?: "PENDING" | "ANSWERED";
}

export interface DirectorChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  reasoning_text?: string;
  action?: string;
  timestamp: string;
  blueprint_card?: EditBlueprint;
  proposal_ids?: string[];
  proposals?: ActionProposalItem[];
  decision_menus?: DecisionMenuItem[];
  mentions?: string[];
  streaming?: boolean;
  tool_status?: string;
}

export interface WorkspaceSnapshot {
  opened: boolean;
  workspace_root: string;
  run_id?: string;
  state_rev?: number;
  brief: Record<string, any> | null;
  media_assets: MediaAssetItem[];
  pipeline_state: PipelineStateSummary | null;
  blueprint: EditBlueprint | null;
  final_artifact: FinalArtifactInfo | null;
  chat_history: DirectorChatMessage[];
  pipeline_running: boolean;
  live_progress?: { message?: string; sub_current?: number; sub_total?: number };
  recent_logs?: Array<{ timestamp: string; level: string; message: string }>;
  recent_workspaces?: string[];
}

export interface NarrativeStyleItem {
  style_id: string;
  display_name: string;
  source_kind: string;
  core_feeling?: string;
  typical_duration_hint?: string;
  taste_profile?: Record<string, unknown>;
  skill_markdown: string;
}

export interface FxStyleItem {
  id: string;
  display_name: string;
  domain_tags: string[];
  summary: string;
  skill_markdown: string;
  preset: {
    palette?: Record<string, string>;
    physics?: { damping?: number; stiffness?: number; mass?: number };
    scene?: Record<string, unknown>;
    when_to_use?: string[];
    anti_patterns?: string[];
    visual_grammar?: Record<string, string>;
    camera_and_pacing?: {
      hook_duration_sec?: number;
      avg_shot_duration_sec?: number;
      camera_sequence?: string[];
    };
    shot_recipes?: Array<{
      name?: string;
      stage_container?: string;
      camera_rig?: string;
      recipe?: string;
    }>;
  };
}

export interface StudioSettingsPayload {
  llm: {
    api_key_set: boolean;
    api_key_masked: string;
    base_url: string;
    model: string;
    vision_model: string;
    vision_base_url?: string;
    vision_api_key_set?: boolean;
    vision_api_key_masked?: string;
    enable_thinking: boolean;
    reasoning_effort: "auto" | "low" | "medium" | "high";
    thinking_protocol: "auto" | "openai" | "deepseek_extra";
  };
  builtin_engine?: {
    ffmpeg_ready: boolean;
    ffprobe_ready: boolean;
    bundled: boolean;
  };
  motion_studio: {
    ready: boolean;
    cli_dir: string;
    cli_command: string;
    config_path?: string;
    autodetected?: boolean;
    experimental_custom_tsx?: boolean;
  };
  tts: {
    voice: string;
    available_voices: Array<{ id: string; label: string }>;
  };
}

export interface NarrativeStyleFileItem {
  rel_path: string;
  content: string;
}

export interface WorkspaceContextDoc {
  source_path: string;
  content: string;
  highlights: string[];
}

export interface SkillsPayload {
  narrative_styles: NarrativeStyleItem[];
  fx_styles: FxStyleItem[];
}

declare global {
  interface Window {
    __CLIPFORGE_API_BASE__?: string;
    __CLIPFORGE_IS_DESKTOP__?: boolean;
    chrome?: {
      webview?: {
        postMessage: (message: unknown) => void;
        addEventListener: (type: "message", listener: (ev: { data: any }) => void) => void;
        removeEventListener: (type: "message", listener: (ev: { data: any }) => void) => void;
      };
    };
  }
}

export function getApiBase(): string {
  const raw = typeof window !== "undefined" ? window.__CLIPFORGE_API_BASE__ : "";
  return raw ? raw.replace(/\/+$/, "") : "";
}

export function resolveApiUrl(path: string): string {
  if (!path) return "";
  if (/^https?:\/\//i.test(path)) return path;
  const base = getApiBase();
  if (!base) return path;
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

export function isDesktopWebView(): boolean {
  return Boolean(typeof window !== "undefined" && window.chrome?.webview);
}

export function postNativeMessage(payload: Record<string, unknown>): boolean {
  if (typeof window !== "undefined" && window.chrome?.webview) {
    window.chrome.webview.postMessage(payload);
    return true;
  }
  return false;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(resolveApiUrl(url), {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data?.error || `HTTP ${res.status}`);
  }
  return data as T;
}

export const studioApi = {
  getHealth: () => requestJson<HealthInfo>("/api/health"),
  getSettings: () => requestJson<StudioSettingsPayload>("/api/settings"),
  saveSettings: (payload: Record<string, unknown>) =>
    requestJson<{ saved: boolean; settings: StudioSettingsPayload; health: HealthInfo }>("/api/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  testSettings: (payload: Record<string, unknown>) =>
    requestJson<{ ok: boolean; latency_ms?: number; message: string }>("/api/settings/test", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getWorkspace: () => requestJson<WorkspaceSnapshot>("/api/workspace"),
  getWorkspaceContext: () => requestJson<WorkspaceContextDoc>("/api/workspace/context"),
  saveWorkspaceContext: (content: string) =>
    requestJson<{ saved: boolean; context: WorkspaceContextDoc; workspace: WorkspaceSnapshot }>(
      "/api/workspace/context",
      {
        method: "POST",
        body: JSON.stringify({ content }),
      }
    ),
  saveMediaNote: (filename: string, note: string) =>
    requestJson<{ saved: boolean; workspace: WorkspaceSnapshot }>("/api/media/note", {
      method: "POST",
      body: JSON.stringify({ filename, note }),
    }),
  reauditMedia: (ignoreCache = true) =>
    requestJson<{ ok: boolean; summary: string; workspace: WorkspaceSnapshot }>("/api/media/reaudit", {
      method: "POST",
      body: JSON.stringify({ ignore_cache: ignoreCache }),
    }),
  clearChat: () =>
    requestJson<{ cleared: boolean; workspace: WorkspaceSnapshot }>("/api/chat/clear", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  abortChat: (streamId: string) =>
    requestJson<{ aborted: boolean; stream_id: string }>("/api/chat/abort", {
      method: "POST",
      body: JSON.stringify({ stream_id: streamId }),
    }),
  truncateChat: (messageId: string) =>
    requestJson<{ truncated: boolean; removed_count: number; expired_proposals: number; workspace: WorkspaceSnapshot }>(
      "/api/chat/truncate",
      {
        method: "POST",
        body: JSON.stringify({ message_id: messageId }),
      }
    ),
  confirmProposal: (proposalId: string) =>
    requestJson<{ ok: boolean; expired?: boolean; error?: string; proposal: ActionProposalItem; workspace: WorkspaceSnapshot }>(
      `/api/chat/proposals/${encodeURIComponent(proposalId)}/confirm`,
      {
        method: "POST",
        body: JSON.stringify({}),
      }
    ),
  rejectProposal: (proposalId: string) =>
    requestJson<{ proposal: ActionProposalItem; workspace: WorkspaceSnapshot }>(
      `/api/chat/proposals/${encodeURIComponent(proposalId)}/reject`,
      {
        method: "POST",
        body: JSON.stringify({}),
      }
    ),
  cancelPipeline: () =>
    requestJson<{ cancelled: boolean; status: string }>("/api/pipeline/cancel", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  openWorkspace: (payload: Record<string, unknown>) =>
    requestJson<WorkspaceSnapshot>("/api/workspace/open", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSkills: () => requestJson<SkillsPayload>("/api/skills"),
  saveCustomFxStyle: (payload: Record<string, unknown>) =>
    requestJson<{ saved: boolean; fx_style: FxStyleItem }>("/api/skills/fx", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportFxStyle: (styleId: string) =>
    requestJson<Record<string, unknown>>(`/api/skills/fx/${encodeURIComponent(styleId)}/export`),
  importFxStyle: (payload: Record<string, unknown>) =>
    requestJson<{ saved: boolean; fx_style: FxStyleItem }>("/api/skills/fx/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getNarrativeStyleFiles: (styleId: string) =>
    requestJson<{ style_id: string; root_dir: string; files: NarrativeStyleFileItem[] }>(
      `/api/styles/${encodeURIComponent(styleId)}/files`
    ),
  saveNarrativeStyleFile: (styleId: string, relPath: string, content: string) =>
    requestJson<{ saved: boolean; style_id: string; rel_path: string }>(
      `/api/styles/${encodeURIComponent(styleId)}/file`,
      {
        method: "PUT",
        body: JSON.stringify({ rel_path: relPath, content }),
      }
    ),
  exportNarrativeStyleZip: (styleId: string) =>
    requestJson<{ style_id: string; filename: string; zip_base64: string }>(
      `/api/styles/${encodeURIComponent(styleId)}/export`
    ),
  importNarrativeStyleZip: (zipBase64: string, styleId?: string) =>
    requestJson<{ imported: boolean; style_id: string }>("/api/styles/import", {
      method: "POST",
      body: JSON.stringify({ zip_base64: zipBase64, style_id: styleId || "" }),
    }),
  saveBlueprint: (blueprint: EditBlueprint) =>
    requestJson<{ saved: boolean; blueprint: EditBlueprint }>("/api/blueprint", {
      method: "POST",
      body: JSON.stringify({ blueprint }),
    }),
  rerenderShot: (shotId: string, dryRun = false) =>
    requestJson<{ started: boolean }>("/api/pipeline/rerender-shot", {
      method: "POST",
      body: JSON.stringify({ shot_id: shotId, dry_run: dryRun }),
    }),
  sendChat: (message: string, dryRun = false) =>
    requestJson<{ reply: DirectorChatMessage; workspace: WorkspaceSnapshot }>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message, dry_run: dryRun }),
    }),
  runPipeline: (pauseAfter?: string | null, dryRun = false) =>
    requestJson<{ started: boolean }>("/api/pipeline/run", {
      method: "POST",
      body: JSON.stringify({ pause_after: pauseAfter ?? null, dry_run: dryRun }),
    }),
  approvePipeline: (note = "", dryRun = false) =>
    requestJson<{ started: boolean }>("/api/pipeline/approve", {
      method: "POST",
      body: JSON.stringify({ note, dry_run: dryRun }),
    }),
  resumePipeline: (pauseAfter?: string | null, dryRun = false) =>
    requestJson<{ started: boolean }>("/api/pipeline/resume", {
      method: "POST",
      body: JSON.stringify({ pause_after: pauseAfter ?? null, dry_run: dryRun }),
    }),
  subscribeEvents: (handlers: {
    onPipelineState?: (state: PipelineStateSummary) => void;
    onStageProgress?: (progress: { message?: string; sub_current?: number; sub_total?: number }) => void;
    onWorkspaceUpdated?: () => void;
    onSkillsUpdated?: () => void;
    onLog?: (log: { timestamp?: string; level: string; message: string }) => void;
  }): EventSource => {
    const es = new EventSource(resolveApiUrl("/api/pipeline/events"));
    es.addEventListener("pipeline_state", (ev) => {
      try {
        handlers.onPipelineState?.(JSON.parse((ev as MessageEvent).data));
      } catch {
        // ignore parse error
      }
    });
    es.addEventListener("stage_progress", (ev) => {
      try {
        handlers.onStageProgress?.(JSON.parse((ev as MessageEvent).data));
      } catch {
        // ignore
      }
    });
    es.addEventListener("workspace_updated", () => handlers.onWorkspaceUpdated?.());
    es.addEventListener("skills_updated", () => handlers.onSkillsUpdated?.());
    es.addEventListener("log", (ev) => {
      try {
        handlers.onLog?.(JSON.parse((ev as MessageEvent).data));
      } catch {
        // ignore
      }
    });
    return es;
  },
};
