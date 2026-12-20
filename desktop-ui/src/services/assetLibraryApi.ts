/**
 * 创作资产中心 API（视觉范式、6 套动效字幕皮肤、内置/本地曲库与配音库、真人干声上传与试听）。
 */

import { resolveApiUrl } from "../api/studio";

export interface VisualParadigmItem {
  paradigm_id: string;
  display_name: string;
  render_pipeline: string;
  protect_sharpness: boolean;
  summary: string;
  best_for: string[];
}

export interface SubtitleEffectItem {
  effect_id: string;
  label: string;
  summary: string;
}

export interface SubtitleStyleItem {
  style_id: string;
  display_name: string;
  summary: string;
  animation: string;
  effect?: string;
  font_family?: string;
  font_size?: number;
  font_weight?: number;
  bg_color?: string;
  border_radius?: number;
  stroke_width?: number;
  position?: string;
  preview_bg: string;
  text_color: string;
  accent_color: string;
  stroke_color: string;
  best_for: string[];
  is_custom?: boolean;
}

export interface MusicTrackItem {
  track_id: string;
  title: string;
  mood: string;
  bpm: number;
  source: string;
  file_path: string;
  stream_url: string;
  tags: string[];
}

export interface VoicePresetItem {
  id: string;
  label: string;
  style: string;
}

export interface LocalVoiceItem {
  id: string;
  name: string;
  source: string;
  file_path: string;
  stream_url: string;
  size_bytes: number;
}

export interface AssetLibraryPayload {
  visual_paradigms: VisualParadigmItem[];
  subtitle_styles: SubtitleStyleItem[];
  subtitle_effects?: SubtitleEffectItem[];
  music_tracks: MusicTrackItem[];
  voice_presets: VoicePresetItem[];
  local_voice_files: LocalVoiceItem[];
  custom_music_dir: string;
  custom_voice_dir: string;
}

async function jsonReq<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(resolveApiUrl(url), {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data as T;
}

export function fileToBase64(file: File): Promise<string> {
  return file.arrayBuffer().then((buf) => {
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  });
}

export const assetLibraryApi = {
  getLibrary: () => jsonReq<AssetLibraryPayload>("/api/assets/library"),
  saveLibraryDirs: (payload: { custom_music_dir?: string; custom_voice_dir?: string }) =>
    jsonReq<{ ok: boolean; library: AssetLibraryPayload }>("/api/assets/libraries", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  uploadHumanVoice: (filename: string, content_base64: string) =>
    jsonReq<{ ok: boolean; file_path: string; stream_url: string; library: AssetLibraryPayload }>(
      "/api/assets/upload-voice",
      { method: "POST", body: JSON.stringify({ filename, content_base64 }) }
    ),
  uploadCustomBgm: (filename: string, content_base64: string) =>
    jsonReq<{ ok: boolean; file_path: string; stream_url: string; library: AssetLibraryPayload }>(
      "/api/assets/upload-bgm",
      { method: "POST", body: JSON.stringify({ filename, content_base64 }) }
    ),
  previewVoice: (voice_id: string, text?: string) =>
    jsonReq<{ ok: boolean; voice_id: string; stream_url: string }>("/api/assets/preview-voice", {
      method: "POST",
      body: JSON.stringify({ voice_id, text }),
    }),
  exportAsset: async (assetType: string, assetId: string) => {
    const q = new URLSearchParams({ type: assetType, id: assetId }).toString();
    const res = await jsonReq<{ ok: boolean; format: "json" | "zip"; filename: string; content_base64: string }>(
      `/api/assets/export?${q}`
    );
    const bin = atob(res.content_base64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    const mime = res.format === "zip" ? "application/zip" : "application/json";
    const blob = new Blob([arr], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = res.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    return res;
  },
  importAsset: async (file: File, assetTypeHint = "") => {
    const content_base64 = await fileToBase64(file);
    return jsonReq<{ ok: boolean; asset_type: string; asset_id: string; name: string; message: string }>(
      "/api/assets/import",
      {
        method: "POST",
        body: JSON.stringify({ filename: file.name, content_base64, asset_type_hint: assetTypeHint }),
      }
    );
  },
};
