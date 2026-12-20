<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import {
  isDesktopWebView,
  postNativeMessage,
  studioApi,
  type HealthInfo,
  type StudioSettingsPayload,
} from "../api/studio";
import RenderEngineCards from "./settings/RenderEngineCards.vue";
import ByokTtsCard, { type ByokPresetItem } from "./settings/ByokTtsCard.vue";

const props = defineProps<{ visible: boolean }>();
const emit = defineEmits<{
  (e: "close"): void;
  (e: "saved", health: HealthInfo): void;
}>();

const desktopMode = computed(() => isDesktopWebView());
const apiKey = ref("");
const apiKeyMasked = ref("");
const apiKeySet = ref(false);
const baseUrl = ref("https://api.openai.com/v1");
const model = ref("gpt-4o-mini");
const visionModel = ref("");
const visionBaseUrl = ref("");
const visionApiKey = ref("");
const visionApiKeySet = ref(false);
const visionApiKeyMasked = ref("");
const enableThinking = ref(false);
const reasoningEffort = ref<"auto" | "low" | "medium" | "high">("medium");
const thinkingProtocol = ref<"auto" | "openai" | "deepseek_extra">("auto");
const builtinFfmpegReady = ref(false);
const builtinBundled = ref(false);
const msCliDir = ref("");
const msConfigPath = ref("");
const msReady = ref(false);
const experimentalCustomTsx = ref(false);
const ttsVoice = ref("zh-CN-YunxiNeural");
const byokProvider = ref("edge_tts");
const byokApiUrl = ref("");
const byokApiKey = ref("");
const byokApiKeySet = ref(false);
const byokApiKeyMasked = ref("");
const byokVoiceId = ref("");
const byokPresets = ref<ByokPresetItem[]>([
  { provider_id: "edge_tts", label_zh: "Edge-TTS（免费内置保底）", label_en: "Edge-TTS", default_api_url: "", default_voice_id: "zh-CN-YunxiNeural", requires_api_key: false, notes: "" },
  { provider_id: "fish_audio", label_zh: "FishAudio（高情感拟真 · BYOK）", label_en: "FishAudio", default_api_url: "https://api.fish.audio/v1/tts", default_voice_id: "default", requires_api_key: true, notes: "" },
  { provider_id: "doubao_tts", label_zh: "豆包语音（BYOK）", label_en: "Doubao TTS", default_api_url: "https://openspeech.bytedance.com/api/v1/tts", default_voice_id: "BV700_V2_streaming", requires_api_key: true, notes: "" },
  { provider_id: "cosyvoice", label_zh: "CosyVoice（BYOK）", label_en: "CosyVoice", default_api_url: "http://127.0.0.1:9880/v1/audio/speech", default_voice_id: "longxiaochun", requires_api_key: false, notes: "" },
]);
const voices = ref<Array<{ id: string; label: string }>>([
  { id: "zh-CN-YunxiNeural", label: "云希 · 男声科技解说 (zh-CN-YunxiNeural)" },
  { id: "zh-CN-XiaoxiaoNeural", label: "晓晓 · 女声温暖自然 (zh-CN-XiaoxiaoNeural)" },
]);

const testing = ref(false);
const saving = ref(false);
const testResult = ref<{ ok: boolean; message: string } | null>(null);

function handleNativeDialog(ev: { data: any }) {
  const data = ev?.data;
  if (data && data.type === "dialog_result" && data.target === "motion_studio" && data.path) {
    msCliDir.value = String(data.path);
  }
}

onMounted(() => window.chrome?.webview?.addEventListener("message", handleNativeDialog));
onUnmounted(() => window.chrome?.webview?.removeEventListener("message", handleNativeDialog));

function pickMotionStudioDir() {
  postNativeMessage({ type: "pick_folder", target: "motion_studio" });
}

async function loadSettings() {
  testResult.value = null;
  try {
    const data: StudioSettingsPayload = await studioApi.getSettings();
    apiKeySet.value = data.llm.api_key_set;
    apiKeyMasked.value = data.llm.api_key_masked;
    apiKey.value = "";
    baseUrl.value = data.llm.base_url || "https://api.openai.com/v1";
    model.value = data.llm.model || "gpt-4o-mini";
    visionModel.value = data.llm.vision_model || "";
    visionBaseUrl.value = data.llm.vision_base_url || "";
    visionApiKeySet.value = Boolean(data.llm.vision_api_key_set);
    visionApiKeyMasked.value = data.llm.vision_api_key_masked || "";
    visionApiKey.value = "";
    enableThinking.value = Boolean(data.llm.enable_thinking);
    reasoningEffort.value = (data.llm.reasoning_effort as any) || "medium";
    thinkingProtocol.value = (data.llm.thinking_protocol as any) || "auto";
    builtinFfmpegReady.value = Boolean(data.builtin_engine?.ffmpeg_ready);
    builtinBundled.value = Boolean(data.builtin_engine?.bundled);
    msCliDir.value = data.motion_studio?.cli_dir || "";
    msConfigPath.value = data.motion_studio?.config_path || "";
    msReady.value = Boolean(data.motion_studio?.ready);
    experimentalCustomTsx.value = Boolean(data.motion_studio?.experimental_custom_tsx);
    ttsVoice.value = data.tts.voice || "zh-CN-YunxiNeural";
    if (data.tts.available_voices?.length) voices.value = data.tts.available_voices;
    const rawTts = data.tts as Record<string, any>;
    if (rawTts.byok) {
      byokProvider.value = rawTts.byok.provider || "edge_tts";
      byokApiUrl.value = rawTts.byok.api_url || "";
      byokApiKeySet.value = Boolean(rawTts.byok.api_key_set);
      byokApiKeyMasked.value = rawTts.byok.api_key_masked || "";
      byokVoiceId.value = rawTts.byok.voice_id || "";
      byokApiKey.value = "";
    }
    if (Array.isArray(rawTts.byok_presets) && rawTts.byok_presets.length) {
      byokPresets.value = rawTts.byok_presets;
    }
  } catch (err) {
    testResult.value = { ok: false, message: `加载配置失败: ${(err as Error).message}` };
  }
}

watch(() => props.visible, (v) => { if (v) loadSettings(); });

async function handleTest() {
  testing.value = true;
  testResult.value = null;
  try {
    testResult.value = await studioApi.testSettings({
      llm: {
        api_key: apiKey.value.trim() || undefined,
        base_url: baseUrl.value.trim(),
        model: model.value.trim(),
        vision_model: visionModel.value.trim() || undefined,
        vision_base_url: visionBaseUrl.value.trim() || undefined,
        vision_api_key: visionApiKey.value.trim() || undefined,
        enable_thinking: enableThinking.value,
        reasoning_effort: reasoningEffort.value,
        thinking_protocol: thinkingProtocol.value,
      },
    });
  } catch (err) {
    testResult.value = { ok: false, message: (err as Error).message };
  } finally {
    testing.value = false;
  }
}

async function handleSave() {
  saving.value = true;
  try {
    const res = await studioApi.saveSettings({
      llm: {
        api_key: apiKey.value.trim() || undefined,
        base_url: baseUrl.value.trim(),
        model: model.value.trim(),
        vision_model: visionModel.value.trim(),
        vision_base_url: visionBaseUrl.value.trim(),
        vision_api_key: visionApiKey.value.trim() || undefined,
        enable_thinking: enableThinking.value,
        reasoning_effort: reasoningEffort.value,
        thinking_protocol: thinkingProtocol.value,
      },
      motion_studio: {
        cli_dir: msCliDir.value.trim(),
        experimental_custom_tsx: experimentalCustomTsx.value,
      },
      tts: {
        voice: ttsVoice.value,
        byok: {
          provider: byokProvider.value,
          api_url: byokApiUrl.value.trim(),
          api_key: byokApiKey.value.trim() || undefined,
          voice_id: byokVoiceId.value.trim(),
        },
      },
    });
    apiKeySet.value = res.settings.llm.api_key_set;
    apiKeyMasked.value = res.settings.llm.api_key_masked;
    apiKey.value = "";
    emit("saved", res.health);
    emit("close");
  } catch (err) {
    testResult.value = { ok: false, message: `保存失败: ${(err as Error).message}` };
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div v-if="visible" class="modal-backdrop" @click.self="emit('close')">
    <div class="settings-dialog">
      <header class="dialog-header">
        <div>
          <h2>⚙ 引擎与模型设置</h2>
          <p>配置大语言模型、MotionStudio 3D 渲染器路径与 TTS 默认音色</p>
        </div>
        <button class="btn-close" @click="emit('close')">✕</button>
      </header>

      <div class="dialog-body">
        <div class="section-label">1. 文本规划与视觉识意模型（OpenAI 兼容接口）</div>

        <label class="field">
          <span>
            API Key
            <em v-if="apiKeySet" class="key-status">已配置 ({{ apiKeyMasked }})，留空则保持原密钥</em>
          </span>
          <input v-model="apiKey" type="password" :placeholder="apiKeySet ? '输入新 API Key 以覆盖，留空保持不变' : 'sk-...'" />
        </label>

        <label class="field">
          <span>Base URL</span>
          <input v-model="baseUrl" type="text" placeholder="https://api.openai.com/v1" />
        </label>

        <div class="row-2">
          <label class="field">
            <span>文本规划模型 (model)</span>
            <input v-model="model" type="text" placeholder="gpt-4o-mini / deepseek-chat / qwen-max" />
          </label>
          <label class="field">
            <span>视觉识意模型 (vision_model，留空复用文本模型)</span>
            <input v-model="visionModel" type="text" placeholder="如 gpt-4o / qwen-vl-max" />
          </label>
        </div>

        <details class="vision-extra">
          <summary>高级：独立视觉识意接口（留空默认复用上方文本模型配置）</summary>
          <div class="row-2" style="margin-top: 8px">
            <label class="field">
              <span>Vision Base URL</span>
              <input v-model="visionBaseUrl" type="text" placeholder="留空复用文本 Base URL" />
            </label>
            <label class="field">
              <span>
                Vision API Key
                <em v-if="visionApiKeySet" class="key-status">已设 ({{ visionApiKeyMasked }})</em>
              </span>
              <input v-model="visionApiKey" type="password" placeholder="留空复用文本 API Key" />
            </label>
          </div>
        </details>

        <div class="thinking-card">
          <div class="thinking-head">
            <label class="toggle-line">
              <input v-model="enableThinking" type="checkbox" />
              <strong>启用深度思考（Thinking / Reasoning）</strong>
            </label>
            <span class="thinking-hint">
              {{ enableThinking ? "超时自动延至 180s · 不支持时自动降级" : "关闭以保持低延迟响应" }}
            </span>
          </div>

          <div class="thinking-controls" :class="{ disabled: !enableThinking }">
            <div class="seg-group">
              <span class="seg-label">推理等级</span>
              <div class="seg-buttons">
                <button
                  v-for="opt in [
                    { id: 'low', label: '低 (low)' },
                    { id: 'medium', label: '中 (medium)' },
                    { id: 'high', label: '高 (high)' },
                    { id: 'auto', label: '自动 (auto)' },
                  ]"
                  :key="opt.id"
                  type="button"
                  :disabled="!enableThinking"
                  :class="{ active: reasoningEffort === opt.id }"
                  @click="reasoningEffort = opt.id as any"
                >
                  {{ opt.label }}
                </button>
              </div>
            </div>

            <label class="proto-select">
              <span>推理协议</span>
              <select v-model="thinkingProtocol" :disabled="!enableThinking">
                <option value="auto">自动识别 (auto)</option>
                <option value="openai">OpenAI 标准 (reasoning_effort)</option>
                <option value="deepseek_extra">DeepSeek/Qwen 扩展 (thinking)</option>
              </select>
            </label>
          </div>
        </div>

        <div class="section-label">2. 视频渲染引擎</div>
        <RenderEngineCards
          :builtin-ffmpeg-ready="builtinFfmpegReady"
          :builtin-bundled="builtinBundled"
          :ms-ready="msReady"
          :ms-config-path="msConfigPath"
          :ms-cli-dir="msCliDir"
          :experimental-custom-tsx="experimentalCustomTsx"
          :desktop-mode="desktopMode"
          @update:ms-cli-dir="msCliDir = $event"
          @update:experimental-custom-tsx="experimentalCustomTsx = $event"
          @autodetect="loadSettings"
          @pick-dir="pickMotionStudioDir"
        />

        <div class="section-label">3. 高情感语音引擎（BYOK）</div>
        <ByokTtsCard
          :provider="byokProvider"
          :api-url="byokApiUrl"
          :api-key="byokApiKey"
          :api-key-set="byokApiKeySet"
          :api-key-masked="byokApiKeyMasked"
          :voice-id="byokVoiceId"
          :presets="byokPresets"
          @update:provider="byokProvider = $event"
          @update:api-url="byokApiUrl = $event"
          @update:api-key="byokApiKey = $event"
          @update:voice-id="byokVoiceId = $event"
        />

        <div class="section-label">3. 神经语音配音（Edge-TTS 默认音色）</div>
        <label class="field">
          <span>默认旁白音色</span>
          <select v-model="ttsVoice">
            <option v-for="v in voices" :key="v.id" :value="v.id">{{ v.label }}</option>
          </select>
        </label>

        <div v-if="testResult" class="test-banner" :class="testResult.ok ? 'ok' : 'err'">
          {{ testResult.message }}
        </div>
      </div>

      <footer class="dialog-footer">
        <button class="btn-secondary" :disabled="testing" @click="handleTest">
          {{ testing ? "测试连通中..." : "测试模型连通性" }}
        </button>
        <div class="right-btns">
          <button class="btn-secondary" @click="emit('close')">取消</button>
          <button class="btn-primary" :disabled="saving" @click="handleSave">
            {{ saving ? "保存中..." : "保存配置" }}
          </button>
        </div>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; z-index: 150; }
.settings-dialog { width: min(620px, 92vw); max-height: 90vh; overflow-y: auto; background: var(--bg-panel); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65); }
.dialog-header { padding: 16px 20px; display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid var(--border-subtle); }
.dialog-header h2 { margin: 0; font-size: 16px; }
.dialog-header p { margin: 4px 0 0; font-size: 12px; color: var(--text-secondary); }
.btn-close { background: none; border: none; color: var(--text-secondary); font-size: 18px; }
.dialog-body { padding: 16px 20px; display: flex; flex-direction: column; gap: 12px; }
.section-label { font-size: 12px; font-weight: 700; color: var(--accent); margin-top: 4px; }
.field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--text-secondary); }
.field input, .field select { background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 8px 10px; font-size: 12px; }
.key-status { font-style: normal; color: var(--success); margin-left: 8px; font-size: 11px; }
.row-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.vision-extra { background: rgba(15, 23, 42, 0.55); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 7px 10px; }
.vision-extra summary { font-size: 11px; color: var(--text-secondary); cursor: pointer; }
.thinking-card { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 10px 12px; display: flex; flex-direction: column; gap: 10px; }
.thinking-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.toggle-line { display: flex; align-items: center; gap: 7px; font-size: 12px; color: var(--text-primary); cursor: pointer; }
.thinking-hint { font-size: 11px; color: var(--text-muted); }
.thinking-controls { display: flex; flex-direction: column; gap: 8px; transition: opacity 0.15s; }
.thinking-controls.disabled { opacity: 0.45; pointer-events: none; }
.seg-group { display: flex; align-items: center; gap: 10px; }
.seg-label { font-size: 11px; color: var(--text-secondary); min-width: 52px; }
.seg-buttons { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; flex: 1; }
.seg-buttons button { padding: 5px 6px; border-radius: 5px; border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-secondary); font-size: 11px; font-weight: 600; }
.seg-buttons button.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
.proto-select { display: flex; align-items: center; gap: 10px; font-size: 11px; color: var(--text-secondary); }
.proto-select span { min-width: 52px; }
.proto-select select { flex: 1; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 5px 8px; font-size: 11px; }
.test-banner { font-size: 12px; padding: 8px 12px; border-radius: var(--radius-sm); }
.test-banner.ok { background: rgba(16, 185, 129, 0.16); border: 1px solid rgba(16, 185, 129, 0.4); color: var(--success); }
.test-banner.err { background: rgba(239, 68, 68, 0.15); border: 1px solid rgba(239, 68, 68, 0.4); color: #fecaca; }
.dialog-footer { padding: 12px 20px; border-top: 1px solid var(--border-subtle); display: flex; justify-content: space-between; align-items: center; }
.right-btns { display: flex; gap: 8px; }
.btn-secondary { padding: 7px 14px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-card); color: var(--text-primary); font-size: 12px; }
.btn-primary { padding: 7px 16px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #081221; font-weight: 700; font-size: 12px; }
</style>
