<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { isDesktopWebView, postNativeMessage, resolveApiUrl } from "../../api/studio";
import { assetLibraryApi, fileToBase64, type AssetLibraryPayload } from "../../services/assetLibraryApi";

const props = defineProps<{
  library: AssetLibraryPayload | null;
  workspaceOpened: boolean;
  activeBgmTrackId: string;
  activeBgmPath: string;
  activeBgmDisabled: boolean;
  activeVoicePath: string;
  activeTtsVoice?: string;
  activeVoiceMode?: string;
}>();

const emit = defineEmits<{
  (e: "refresh-library"): void;
  (e: "apply-audio", payload: Record<string, unknown>, msg: string): void;
  (e: "export-asset", assetType: string, assetId: string): void;
  (e: "status", payload: { kind: "ok" | "err"; text: string }): void;
}>();

const desktopMode = computed(() => isDesktopWebView());
const customMusicDir = ref("");
const customVoiceDir = ref("");
const playingUrl = ref("");
const audioEl = ref<HTMLAudioElement | null>(null);
const previewingVoice = ref("");
const localSelectedVoice = ref(props.activeTtsVoice || "zh-CN-YunxiNeural");
const voiceUploadRef = ref<HTMLInputElement | null>(null);
const bgmUploadRef = ref<HTMLInputElement | null>(null);

watch(
  () => props.activeTtsVoice,
  (v) => {
    if (v) localSelectedVoice.value = v;
  },
  { immediate: true }
);

function selectTtsVoice(voiceId: string, label: string) {
  localSelectedVoice.value = voiceId;
  emit("apply-audio", { voice_mode: "tts", voice_path: "", voice_source: "tts", tts_voice: voiceId }, `已切换默认 AI 音色：${label}`);
}

function toggleVoiceEnabled(checked: boolean) {
  if (checked) {
    emit(
      "apply-audio",
      { voice_mode: "tts", voice_path: "", voice_source: "tts", tts_voice: localSelectedVoice.value },
      "已勾选添加人声配音"
    );
  } else {
    emit("apply-audio", { voice_mode: "none", voice_path: "" }, "已取消勾选配音（成片不加人声配音）");
  }
}

watch(
  () => props.library,
  (lib) => {
    if (!lib) return;
    customMusicDir.value = lib.custom_music_dir || "";
    customVoiceDir.value = lib.custom_voice_dir || "";
  },
  { immediate: true }
);

function handleNativeDialog(ev: { data: any }) {
  const d = ev?.data;
  if (!d || d.type !== "dialog_result" || !d.path) return;
  if (d.target === "custom_music_dir") {
    customMusicDir.value = String(d.path);
    saveDirs();
  } else if (d.target === "custom_voice_dir") {
    customVoiceDir.value = String(d.path);
    saveDirs();
  }
}

onMounted(() => window.chrome?.webview?.addEventListener("message", handleNativeDialog));
onUnmounted(() => {
  window.chrome?.webview?.removeEventListener("message", handleNativeDialog);
  audioEl.value?.pause();
});

function playUrl(streamUrl: string) {
  const full = resolveApiUrl(streamUrl);
  if (playingUrl.value === full && audioEl.value && !audioEl.value.paused) {
    audioEl.value.pause();
    playingUrl.value = "";
    return;
  }
  playingUrl.value = full;
  if (audioEl.value) {
    audioEl.value.src = full;
    audioEl.value.play().catch(() => {});
  }
}

async function saveDirs() {
  try {
    await assetLibraryApi.saveLibraryDirs({
      custom_music_dir: customMusicDir.value.trim(),
      custom_voice_dir: customVoiceDir.value.trim(),
    });
    emit("refresh-library");
    emit("status", { kind: "ok", text: "本地曲库 / 配音库路径已保存并扫描" });
  } catch (err) {
    emit("status", { kind: "err", text: `保存目录失败：${(err as Error).message}` });
  }
}

async function handlePreviewVoice(voiceId: string) {
  previewingVoice.value = voiceId;
  try {
    const res = await assetLibraryApi.previewVoice(voiceId);
    playUrl(res.stream_url);
  } catch (err) {
    emit("status", { kind: "err", text: `试听失败：${(err as Error).message}` });
  } finally {
    previewingVoice.value = "";
  }
}

async function handleVoiceUpload(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0];
  if (!f) return;
  try {
    const b64 = await fileToBase64(f);
    await assetLibraryApi.uploadHumanVoice(f.name, b64);
    emit("refresh-library");
    emit("status", { kind: "ok", text: `已上传真人配音 ${f.name} 并绑定为当前工作区人声主轨` });
  } catch (err) {
    emit("status", { kind: "err", text: `上传配音失败：${(err as Error).message}` });
  } finally {
    (ev.target as HTMLInputElement).value = "";
  }
}

async function handleBgmUpload(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0];
  if (!f) return;
  try {
    const b64 = await fileToBase64(f);
    await assetLibraryApi.uploadCustomBgm(f.name, b64);
    emit("refresh-library");
    emit("status", { kind: "ok", text: `已上传背景音乐 ${f.name} 并设为当前工作区 BGM` });
  } catch (err) {
    emit("status", { kind: "err", text: `上传音乐失败：${(err as Error).message}` });
  } finally {
    (ev.target as HTMLInputElement).value = "";
  }
}
</script>

<template>
  <div class="audio-wrap">
    <audio ref="audioEl" @ended="playingUrl = ''" />
    <input ref="voiceUploadRef" type="file" accept=".wav,.mp3,.m4a,.aac,.ogg" style="display: none" @change="handleVoiceUpload" />
    <input ref="bgmUploadRef" type="file" accept=".wav,.mp3,.m4a,.aac,.ogg" style="display: none" @change="handleBgmUpload" />

    <!-- 1. 配音与真人干声 -->
    <section class="sec-box">
      <div class="sec-head">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
          <input
            type="checkbox"
            :checked="activeVoiceMode !== 'none'"
            :disabled="!workspaceOpened"
            style="width:16px;height:16px;accent-color:var(--accent);cursor:pointer;"
            @change="toggleVoiceEnabled(($event.target as HTMLInputElement).checked)"
          />
          <h3 style="margin:0;">🎙 添加人声配音（勾选添加，取消勾选则不加配音）</h3>
        </label>
        <button class="btn-accent-sm" :disabled="!workspaceOpened || activeVoiceMode === 'none'" @click="voiceUploadRef?.click()">
          ↑ 上传真人干声录音
        </button>
      </div>

      <div :style="activeVoiceMode === 'none' ? 'opacity:0.42;pointer-events:none;' : ''">

      <div class="dir-row">
        <input v-model="customVoiceDir" placeholder="可选：输入或浏览你的本地配音素材库目录..." />
        <button v-if="desktopMode" class="btn-sm" @click="postNativeMessage({ type: 'pick_folder', target: 'custom_voice_dir' })">浏览</button>
        <button class="btn-sm" @click="saveDirs">保存扫描</button>
      </div>

      <div class="list-grid">
        <div
          v-for="v in library?.voice_presets || []"
          :key="v.id"
          class="item-row"
          :class="{ active: !activeVoicePath && localSelectedVoice === v.id }"
        >
          <div><strong>{{ v.label }}</strong><div class="sub-mono">{{ v.id }}</div></div>
          <div class="row-btns">
            <button class="btn-tiny" :disabled="previewingVoice === v.id" @click="handlePreviewVoice(v.id)">
              {{ previewingVoice === v.id ? "合成中..." : "▶ 试听" }}
            </button>
            <button class="btn-tiny" title="导出音色资产包" @click="emit('export-asset', 'audio_voice', v.id)">↓</button>
            <button
              class="btn-tiny primary"
              :disabled="!workspaceOpened"
              @click="selectTtsVoice(v.id, v.label)"
            >
              {{ !activeVoicePath && localSelectedVoice === v.id ? "✓ 使用中" : "使用" }}
            </button>
          </div>
        </div>
        <div v-for="lv in library?.local_voice_files || []" :key="lv.id" class="item-row" :class="{ active: activeVoicePath === lv.file_path }">
          <div><strong>{{ lv.name }}</strong><div class="sub-mono">{{ lv.source === "uploaded_human" ? "已上传真人干声" : "本地配音库" }}</div></div>
          <div class="row-btns">
            <button class="btn-tiny" @click="playUrl(lv.stream_url)">▶ 试听</button>
            <button class="btn-tiny" title="导出音频资产包" @click="emit('export-asset', 'audio_voice', lv.id)">↓</button>
            <button class="btn-tiny primary" :disabled="!workspaceOpened" @click="emit('apply-audio', { voice_path: lv.file_path, voice_source: lv.source }, `已绑定人声：${lv.name}`)">设为旁白</button>
          </div>
        </div>
      </div>
      </div>
    </section>

    <!-- 2. 背景音乐曲库 -->
    <section class="sec-box">
      <div class="sec-head">
        <h3>🎵 背景音乐曲库（内置免费多情绪 + 本地曲库 + 上传）</h3>
        <div class="row-btns">
          <button class="btn-sm" :disabled="!workspaceOpened" @click="emit('apply-audio', { bgm_disabled: !activeBgmDisabled }, activeBgmDisabled ? '已开启背景音乐' : '已关闭背景音乐')">
            {{ activeBgmDisabled ? "已静音 · 点击开启" : "关闭 BGM" }}
          </button>
          <button class="btn-accent-sm" :disabled="!workspaceOpened" @click="bgmUploadRef?.click()">↑ 上传单首 BGM</button>
        </div>
      </div>

      <div class="dir-row">
        <input v-model="customMusicDir" placeholder="可选：输入或浏览你的本地音乐曲库目录..." />
        <button v-if="desktopMode" class="btn-sm" @click="postNativeMessage({ type: 'pick_folder', target: 'custom_music_dir' })">浏览</button>
        <button class="btn-sm" @click="saveDirs">保存扫描</button>
      </div>

      <div class="list-grid">
        <div
          v-for="m in library?.music_tracks || []"
          :key="m.track_id"
          class="item-row"
          :class="{ active: !activeBgmDisabled && (activeBgmTrackId === m.track_id || activeBgmPath === m.file_path) }"
        >
          <div>
            <strong>{{ m.title }}</strong>
            <div class="sub-mono">{{ m.source === "builtin" ? `内置免费 · ${m.bpm} BPM` : m.source }} · {{ m.tags.join(" / ") }}</div>
          </div>
          <div class="row-btns">
            <button class="btn-tiny" @click="playUrl(m.stream_url)">
              {{ playingUrl === resolveApiUrl(m.stream_url) ? "■ 停止" : "▶ 试听" }}
            </button>
            <button class="btn-tiny" title="导出配乐资产包 (.cfasset.zip)" @click="emit('export-asset', 'audio_bgm', m.track_id)">↓</button>
            <button class="btn-tiny primary" :disabled="!workspaceOpened" @click="emit('apply-audio', { bgm_track_id: m.track_id, bgm_path: m.file_path, bgm_disabled: false }, `已选用背景音乐：${m.title}`)">使用</button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.audio-wrap { display: flex; flex-direction: column; gap: 14px; }
.sec-box { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; }
.sec-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.sec-head h3 { margin: 0; font-size: 13px; }
.dir-row { display: flex; gap: 8px; }
.dir-row input { flex: 1; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 6px 10px; font-size: 12px; }
.list-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; max-height: 220px; overflow-y: auto; }
.item-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 10px; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); font-size: 12px; }
.item-row.active { border-color: var(--accent); background: rgba(56, 189, 248, 0.08); }
.sub-mono { font-size: 10px; color: var(--text-muted); font-family: var(--font-mono); margin-top: 2px; }
.row-btns { display: flex; gap: 5px; flex-shrink: 0; }
.btn-sm { padding: 5px 10px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-panel); color: var(--text-secondary); font-size: 11px; font-weight: 600; }
.btn-accent-sm { padding: 5px 12px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #061220; font-size: 11px; font-weight: 700; }
.btn-tiny { padding: 3px 8px; border-radius: 4px; border: 1px solid var(--border-subtle); background: var(--bg-card); color: var(--text-secondary); font-size: 11px; }
.btn-tiny.primary { border-color: var(--border-strong); background: var(--accent-soft); color: var(--accent); font-weight: 600; }
</style>
