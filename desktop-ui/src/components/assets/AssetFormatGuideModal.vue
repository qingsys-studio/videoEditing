<script setup lang="ts">
import { ref } from "vue";

defineProps<{ visible: boolean }>();
const emit = defineEmits<{ (e: "close"): void }>();

const activeKind = ref("fx_style");
const copied = ref(false);

const formats: Record<string, { label: string; ext: string; note: string; sample: string }> = {
  fx_style: {
    label: "色调与氛围预设",
    ext: ".cfasset.json",
    note: "定义专属频道配色、光影质感、镜头节奏与适用题材，导入后立即出现在「④ 色调与氛围」。",
    sample: `{
  "schema_version": "1.0",
  "asset_type": "fx_style",
  "id": "my-warm-studio",
  "name": "暖阳杂志风",
  "payload": {
    "display_name": "暖阳杂志风",
    "summary": "暖米白纸感 + 琥珀金点缀 + 柔和呼吸运镜",
    "palette": { "bg": "#F7F3EA", "primary": "#1E293B", "accent": "#E5A952" },
    "when_to_use": ["品牌故事", "知识科普", "高端产品发布"]
  }
}`,
  },
  subtitle_style: {
    label: "动效字幕花样",
    ext: ".cfasset.json",
    note: "自定义字体、描边、背景胶囊、入场特效与字号，导入后立即可在「② 动效字幕」选用。",
    sample: `{
  "schema_version": "1.0",
  "asset_type": "subtitle_style",
  "id": "custom_amber_glow",
  "name": "琥珀电影字幕",
  "payload": {
    "id": "custom_amber_glow",
    "display_name": "琥珀电影字幕",
    "animation": "fade_clean",
    "font_size": 48,
    "text_color": "#FDE68A",
    "bg_color": "rgba(15,23,42,0.72)"
  }
}`,
  },
  audio: {
    label: "配音与配乐",
    ext: ".cfasset.zip / .wav / .mp3",
    note: "支持直接上传本地 .wav / .mp3 音乐与真人干声，或导入打包好的标准 .cfasset.zip 音频资产包。",
    sample: `{
  "schema_version": "1.0",
  "asset_type": "audio_bgm",
  "id": "my_ambient_track",
  "name": "极简电子氛围",
  "payload": { "mood": "minimal_tech", "bpm": 108 }
}`,
  },
  three_vault: {
    label: "3D 灵感作品",
    ext: ".cfasset.json / .tsx / .glsl",
    note: "把你喜欢的开源 3D 效果代码（Three.js / Shader）整理为标准包导入，AI 创作时将吸收其光影与运动基因。",
    sample: `{
  "schema_version": "1.0",
  "asset_type": "three_vault",
  "id": "floating_prism_ref",
  "name": "悬浮折射棱镜灵感",
  "payload": {
    "title": "悬浮折射棱镜灵感",
    "tags": ["glass", "refraction", "studio"],
    "code_snippet": "// Three.js PBR 折射材质与运动参考片段"
  }
}`,
  },
};

function copySample() {
  const txt = formats[activeKind.value]?.sample || "";
  navigator.clipboard?.writeText(txt);
  copied.value = true;
  setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
  <div v-if="visible" class="fmt-backdrop" @click.self="emit('close')">
    <div class="fmt-dialog">
      <div class="fmt-head">
        <div>
          <h4>📄 资产包导入 / 导出数据格式说明</h4>
          <p>所有资产均采用统一标准包格式（.cfasset.json / .cfasset.zip），也可直接点任意卡片的「↓ 导出」获取现成模板。</p>
        </div>
        <button type="button" class="btn-x" @click="emit('close')">✕</button>
      </div>

      <div class="fmt-tabs">
        <button
          v-for="(item, key) in formats"
          :key="key"
          type="button"
          class="fmt-tab"
          :class="{ active: activeKind === key }"
          @click="activeKind = key"
        >
          {{ item.label }}
        </button>
      </div>

      <div class="fmt-body">
        <div class="fmt-meta">
          <span class="ext-pill">支持后缀：{{ formats[activeKind].ext }}</span>
          <span class="fmt-note">{{ formats[activeKind].note }}</span>
        </div>
        <div class="code-head">
          <span>标准示例模板</span>
          <button type="button" class="btn-copy" @click="copySample">{{ copied ? "已复制 ✓" : "复制示例 JSON" }}</button>
        </div>
        <pre class="code-box">{{ formats[activeKind].sample }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fmt-backdrop { position: fixed; inset: 0; z-index: 120; background: rgba(2, 6, 23, 0.72); display: flex; align-items: center; justify-content: center; padding: 20px; }
.fmt-dialog { width: min(640px, 94vw); border-radius: 12px; background: var(--bg-panel); border: 1px solid var(--border-strong); padding: 18px 20px; display: flex; flex-direction: column; gap: 12px; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55); }
.fmt-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.fmt-head h4 { margin: 0; font-size: 15px; }
.fmt-head p { margin: 4px 0 0; font-size: 11.5px; color: var(--text-muted); }
.btn-x { background: transparent; border: 1px solid var(--border-subtle); color: var(--text-secondary); border-radius: 6px; width: 26px; height: 26px; cursor: pointer; }
.fmt-tabs { display: flex; flex-wrap: wrap; gap: 6px; }
.fmt-tab { padding: 5px 11px; border-radius: 999px; border: 1px solid var(--border-subtle); background: var(--bg-card); color: var(--text-secondary); font-size: 11.5px; cursor: pointer; }
.fmt-tab.active { border-color: var(--accent); color: var(--accent); background: rgba(56, 189, 248, 0.12); font-weight: 700; }
.fmt-body { display: flex; flex-direction: column; gap: 8px; }
.fmt-meta { display: flex; flex-direction: column; gap: 5px; font-size: 12px; }
.ext-pill { align-self: flex-start; font-family: var(--font-mono); font-size: 11px; padding: 2px 8px; border-radius: 5px; background: rgba(16, 185, 129, 0.15); color: #6ee7b7; }
.fmt-note { color: var(--text-secondary); line-height: 1.5; }
.code-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: var(--text-muted); }
.btn-copy { padding: 3px 9px; border-radius: 5px; border: 1px solid var(--border-strong); background: transparent; color: var(--accent); font-size: 11px; cursor: pointer; }
.code-box { margin: 0; padding: 12px; border-radius: 8px; background: rgba(2, 6, 23, 0.8); border: 1px solid var(--border-subtle); font-family: var(--font-mono); font-size: 11.5px; color: #cbd5e1; overflow-x: auto; line-height: 1.5; }
</style>
