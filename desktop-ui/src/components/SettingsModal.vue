<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import {
  isDesktopWebView,
  postNativeMessage,
  studioApi,
  type HealthInfo,
  type StudioSettingsPayload,
} from "../api/studio";

const props = defineProps<{
  visible: boolean;
}>();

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
const msCliDir = ref("");
const msSource = ref("");
const msReady = ref(false);
const ttsVoice = ref("zh-CN-YunxiNeural");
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

onMounted(() => {
  window.chrome?.webview?.addEventListener("message", handleNativeDialog);
});

onUnmounted(() => {
  window.chrome?.webview?.removeEventListener("message", handleNativeDialog);
});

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
    msCliDir.value = data.motion_studio?.cli_dir || "";
    msSource.value = data.motion_studio?.source || "";
    msReady.value = Boolean(data.motion_studio?.ready);
    ttsVoice.value = data.tts.voice || "zh-CN-YunxiNeural";
    if (data.tts.available_voices?.length) {
      voices.value = data.tts.available_voices;
    }
  } catch (err) {
    testResult.value = { ok: false, message: `加载配置失败: ${(err as Error).message}` };
  }
}

watch(
  () => props.visible,
  (v) => {
    if (v) loadSettings();
  }
);

async function handleTest() {
  testing.value = true;
  testResult.value = null;
  try {
    testResult.value = await studioApi.testSettings({
      llm: {
        api_key: apiKey.value.trim() || undefined,
        base_url: baseUrl.value.trim(),
        model: model.value.trim(),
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
      },
      motion_studio: {
        cli_dir: msCliDir.value.trim(),
      },
      tts: {
        voice: ttsVoice.value,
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
          <p>配置大语言模型、MotionStudio 3D 渲染器路径（支持自动探测）与 TTS 默认音色</p>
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
          <input
            v-model="apiKey"
            type="password"
            :placeholder="apiKeySet ? '输入新 API Key 以覆盖，留空保持不变' : 'sk-...'"
          />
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

        <div class="section-label">2. MotionStudio 3D 渲染器路径</div>
        <label class="field">
          <span>
            MotionStudio 目录 (包含 cli.mjs)
            <em v-if="msReady" class="key-status">已就绪 ({{ msSource }})</em>
            <em v-else class="key-warn">未检测到，将回退高对比占位渲染</em>
          </span>
          <div class="path-row">
            <input
              v-model="msCliDir"
              type="text"
              placeholder="留空自动探测同级 motion-studio 或 D:\soft\MotionStudio"
            />
            <button v-if="desktopMode" type="button" class="btn-browse" @click="pickMotionStudioDir">
              浏览目录
            </button>
          </div>
        </label>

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
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(2, 6, 23, 0.72);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 150;
}

.settings-dialog {
  width: min(620px, 92vw);
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  overflow: hidden;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
}

.dialog-header {
  padding: 16px 20px;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  border-bottom: 1px solid var(--border-subtle);
}

.dialog-header h2 {
  margin: 0;
  font-size: 16px;
}

.dialog-header p {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--text-secondary);
}

.btn-close {
  background: none;
  border: none;
  color: var(--text-secondary);
  font-size: 18px;
}

.dialog-body {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--accent);
  margin-top: 4px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 12px;
  color: var(--text-secondary);
}

.key-status {
  font-style: normal;
  color: var(--success);
  margin-left: 8px;
  font-size: 11px;
}

.key-warn {
  font-style: normal;
  color: var(--warning);
  margin-left: 8px;
  font-size: 11px;
}

.path-row {
  display: flex;
  gap: 8px;
}

.path-row input {
  flex: 1;
}

.btn-browse {
  padding: 0 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--accent);
  font-size: 12px;
  font-weight: 600;
}

.field input,
.field select {
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  font-size: 12px;
}

.row-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.test-banner {
  font-size: 12px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
}

.test-banner.ok {
  background: rgba(16, 185, 129, 0.16);
  border: 1px solid rgba(16, 185, 129, 0.4);
  color: var(--success);
}

.test-banner.err {
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid rgba(239, 68, 68, 0.4);
  color: #fecaca;
}

.dialog-footer {
  padding: 12px 20px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.right-btns {
  display: flex;
  gap: 8px;
}

.btn-secondary {
  padding: 7px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
}

.btn-primary {
  padding: 7px 16px;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--accent);
  color: #081221;
  font-weight: 700;
  font-size: 12px;
}
</style>
