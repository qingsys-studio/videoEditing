<script setup lang="ts">
export interface ByokPresetItem {
  provider_id: string;
  label_zh: string;
  label_en: string;
  default_api_url: string;
  default_voice_id: string;
  requires_api_key: boolean;
  notes: string;
}

const props = defineProps<{
  provider: string;
  apiUrl: string;
  apiKey: string;
  apiKeySet: boolean;
  apiKeyMasked: string;
  voiceId: string;
  presets: ByokPresetItem[];
}>();

const emit = defineEmits<{
  (e: "update:provider", val: string): void;
  (e: "update:apiUrl", val: string): void;
  (e: "update:apiKey", val: string): void;
  (e: "update:voiceId", val: string): void;
}>();

function onProviderChange(nextId: string) {
  emit("update:provider", nextId);
  const found = props.presets.find((p) => p.provider_id === nextId);
  if (found) {
    emit("update:apiUrl", found.default_api_url);
    emit("update:voiceId", found.default_voice_id);
  }
}
</script>

<template>
  <div class="byok-tts-card">
    <div class="byok-row">
      <label class="field">
        <span>高情感语音供应商（BYOK）</span>
        <select :value="provider" @change="onProviderChange(($event.target as HTMLSelectElement).value)">
          <option v-for="p in presets" :key="p.provider_id" :value="p.provider_id">
            {{ p.label_zh }}
          </option>
        </select>
      </label>
      <label v-if="provider !== 'edge_tts'" class="field">
        <span>音色 / 角色 ID</span>
        <input
          type="text"
          :value="voiceId"
          placeholder="例如 default / BV700_V2_streaming / longxiaochun"
          @input="emit('update:voiceId', ($event.target as HTMLInputElement).value)"
        />
      </label>
    </div>

    <div v-if="provider !== 'edge_tts'" class="byok-row">
      <label class="field">
        <span>API Endpoint</span>
        <input
          type="text"
          :value="apiUrl"
          placeholder="https://api.fish.audio/v1/tts"
          @input="emit('update:apiUrl', ($event.target as HTMLInputElement).value)"
        />
      </label>
      <label class="field">
        <span>API Key {{ apiKeySet ? `(已保存 ${apiKeyMasked})` : "" }}</span>
        <input
          type="password"
          :value="apiKey"
          placeholder="留空则保留已保存的密钥"
          @input="emit('update:apiKey', ($event.target as HTMLInputElement).value)"
        />
      </label>
    </div>
  </div>
</template>

<style scoped>
.byok-tts-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 10px;
  background: rgba(15, 23, 42, 0.55);
  border: 1px solid rgba(148, 163, 184, 0.22);
}
.byok-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #cbd5e1; }
.field input, .field select {
  padding: 7px 10px;
  border-radius: 7px;
  border: 1px solid rgba(148, 163, 184, 0.28);
  background: rgba(2, 6, 23, 0.72);
  color: #f8fafc;
  font-size: 12.5px;
}
</style>
