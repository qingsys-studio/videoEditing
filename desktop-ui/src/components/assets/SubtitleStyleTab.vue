<script setup lang="ts">
import { ref, watch } from "vue";
import type { SubtitleEffectItem, SubtitleStyleItem } from "../../services/assetLibraryApi";

const props = defineProps<{
  styles: SubtitleStyleItem[];
  effects: SubtitleEffectItem[];
  activeStyleId: string;
  fontSize: number;
  activeEffect: string;
  enabled: boolean;
}>();

const emit = defineEmits<{
  (e: "select", styleId: string): void;
  (e: "toggle-enabled", enabled: boolean): void;
  (e: "update-font-size", size: number): void;
  (e: "select-effect", effectId: string): void;
  (e: "export-asset", styleId: string): void;
}>();

const localFontSize = ref(props.fontSize || 48);
watch(
  () => props.fontSize,
  (v) => {
    if (v) localFontSize.value = v;
  }
);

function previewScale(): number {
  return Math.max(0.76, Math.min(1.38, localFontSize.value / 48));
}

function previewCaptionStyle(st: SubtitleStyleItem): Record<string, string> {
  const res: Record<string, string> = {
    color: st.text_color,
    "--sub-accent": st.accent_color,
    "--sub-stroke": st.stroke_color,
    fontSize: `${Math.round(16 * previewScale())}px`,
  };
  if (st.bg_color && st.bg_color !== "transparent" && !["comic_impact", "paper_minimal"].includes(st.style_id)) {
    res.background = st.bg_color;
    res.padding = "4px 14px";
    res.borderRadius = `${Math.min(999, st.border_radius || 8)}px`;
  }
  return res;
}
</script>

<template>
  <div class="sub-tab-wrap">
    <label class="toggle-bar">
      <input
        type="checkbox"
        :checked="enabled"
        @change="emit('toggle-enabled', ($event.target as HTMLInputElement).checked)"
      />
      <div>
        <strong>添加动效字幕</strong>
        <span>{{ enabled ? "已勾选：成片将按下方选中的花样、字号与动态特效渲染字幕" : "未勾选：成片不添加任何字幕（纯画面 + 音乐/配音）" }}</span>
      </div>
    </label>

    <div class="controls-panel" :class="{ disabled: !enabled }">
      <div class="size-row">
        <div class="ctrl-label">
          <strong>字号大小</strong>
          <span class="size-badge">{{ localFontSize }} px</span>
        </div>
        <input
          v-model.number="localFontSize"
          type="range"
          min="28"
          max="84"
          step="2"
          class="size-slider"
          @change="emit('update-font-size', localFontSize)"
        />
        <div class="size-presets">
          <button type="button" :class="{ active: localFontSize === 36 }" @click="localFontSize = 36; emit('update-font-size', 36)">精巧 36</button>
          <button type="button" :class="{ active: localFontSize === 48 }" @click="localFontSize = 48; emit('update-font-size', 48)">标准 48</button>
          <button type="button" :class="{ active: localFontSize === 62 }" @click="localFontSize = 62; emit('update-font-size', 62)">大字 62</button>
          <button type="button" :class="{ active: localFontSize === 76 }" @click="localFontSize = 76; emit('update-font-size', 76)">超大 76</button>
        </div>
      </div>

      <div class="effect-row">
        <div class="ctrl-label">
          <strong>字幕动态特效</strong>
          <span class="ctrl-hint">覆盖或跟随花样默认特效</span>
        </div>
        <div class="effect-chips">
          <button
            v-for="ef in effects"
            :key="ef.effect_id"
            type="button"
            class="eff-chip"
            :class="{ active: (activeEffect || 'auto') === ef.effect_id }"
            :title="ef.summary"
            @click="emit('select-effect', ef.effect_id)"
          >
            {{ ef.label }}
          </button>
        </div>
      </div>
    </div>

    <div class="sub-grid" :class="{ disabled: !enabled }">
      <div class="sub-card" :class="{ active: activeStyleId === 'auto' }" @click="emit('select', 'auto')">
        <div class="preview-stage auto-stage">
          <span class="preview-pill">AUTO · 智能匹配</span>
        </div>
        <div class="card-info">
          <strong>智能按画面花样匹配（推荐）</strong>
          <p>棚拍 3D 配黑金烫金，白板图解配极简深灰，UI 演示配毛玻璃胶囊，自动避让大字。</p>
        </div>
      </div>

      <div
        v-for="st in styles"
        :key="st.style_id"
        class="sub-card"
        :class="{ active: activeStyleId === st.style_id }"
        @click="emit('select', st.style_id)"
      >
        <div class="preview-stage" :style="{ background: st.preview_bg }">
          <span class="sample-caption" :class="st.style_id" :style="previewCaptionStyle(st)">
            让视频创作<em class="hl">更高级</em>
          </span>
        </div>
        <div class="card-info">
          <div class="info-head">
            <strong>{{ st.display_name }}</strong>
            <div class="info-right">
              <span class="anim-tag">{{ st.effect || st.animation }}</span>
              <button type="button" class="btn-exp" title="导出标准字幕资产包 (.cfasset.json)" @click.stop="emit('export-asset', st.style_id)">
                ↓ 导出
              </button>
            </div>
          </div>
          <p>{{ st.summary }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sub-tab-wrap { display: flex; flex-direction: column; gap: 12px; }
.toggle-bar { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-radius: var(--radius-md); background: rgba(56, 189, 248, 0.08); border: 1px solid rgba(56, 189, 248, 0.28); cursor: pointer; }
.toggle-bar input[type="checkbox"] { width: 17px; height: 17px; accent-color: var(--accent); cursor: pointer; }
.toggle-bar strong { display: block; font-size: 13px; color: var(--text-primary); }
.toggle-bar span { display: block; font-size: 11.5px; color: var(--text-secondary); margin-top: 2px; }
.controls-panel { display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; border-radius: var(--radius-md); background: var(--bg-card); border: 1px solid var(--border-subtle); transition: opacity 0.15s; }
.controls-panel.disabled, .sub-grid.disabled { opacity: 0.42; pointer-events: none; }
.size-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.ctrl-label { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-primary); min-width: 112px; }
.size-badge { font-family: var(--font-mono); font-size: 11px; color: var(--accent); background: var(--accent-soft); padding: 2px 7px; border-radius: 999px; font-weight: 700; }
.ctrl-hint { font-size: 11px; color: var(--text-muted); }
.size-slider { flex: 1; min-width: 160px; accent-color: var(--accent); cursor: pointer; }
.size-presets { display: flex; gap: 5px; }
.size-presets button { padding: 3px 8px; border-radius: 5px; border: 1px solid var(--border-subtle); background: transparent; color: var(--text-secondary); font-size: 11px; cursor: pointer; }
.size-presets button.active { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); font-weight: 700; }
.effect-row { display: flex; flex-direction: column; gap: 6px; }
.effect-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.eff-chip { padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border-subtle); background: rgba(15, 23, 42, 0.55); color: var(--text-secondary); font-size: 11.5px; cursor: pointer; }
.eff-chip.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); font-weight: 700; }
.sub-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; transition: opacity 0.15s; }
.sub-card { background: var(--bg-card); border: 1.5px solid var(--border-subtle); border-radius: var(--radius-md); overflow: hidden; cursor: pointer; transition: border-color 0.15s; }
.sub-card:hover { border-color: var(--border-strong); }
.sub-card.active { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35); }
.preview-stage { height: 76px; display: flex; align-items: center; justify-content: center; padding: 10px; overflow: hidden; }
.auto-stage { background: linear-gradient(135deg, #0f172a, #1e293b); }
.preview-pill { font-size: 12px; font-weight: 800; color: var(--accent); padding: 4px 12px; border-radius: 999px; border: 1px solid rgba(56, 189, 248, 0.45); background: rgba(56, 189, 248, 0.12); }
.sample-caption { font-weight: 800; letter-spacing: 0.5px; white-space: nowrap; }
.sample-caption .hl { font-style: normal; color: var(--sub-accent); margin-left: 2px; }
.sample-caption.modern_outline { text-shadow: -1.5px -1.5px 0 #090d16, 1.5px -1.5px 0 #090d16, -1.5px 1.5px 0 #090d16, 1.5px 1.5px 0 #090d16; }
.sample-caption.kinetic_karaoke .hl { display: inline-block; transform: scale(1.15); }
.sample-caption.neon_cyber_glow { text-shadow: 0 0 10px #22d3ee, 0 0 22px #22d3ee; }
.sample-caption.gold_luxury_serif { font-family: Georgia, serif; letter-spacing: 2px; text-shadow: 0 2px 10px rgba(245, 158, 11, 0.5); }
.sample-caption.typewriter_terminal { font-family: var(--font-mono); }
.sample-caption.pop_candy_bounce { text-shadow: -2px -2px 0 #4c1d95, 2px -2px 0 #4c1d95, -2px 2px 0 #4c1d95, 2px 2px 0 #4c1d95; }
.sample-caption.comic_impact { background: #0b0b0f; border: 3px solid #ff2e63; box-shadow: 4px 4px 0 #00f5d4; padding: 4px 14px; font-style: italic; transform: rotate(-2deg); }
.sample-caption.paper_minimal { background: rgba(255, 255, 255, 0.92); border: 1px solid rgba(15, 23, 42, 0.12); border-radius: 8px; padding: 5px 14px; }
.sample-caption.cinema_serif { font-family: Georgia, serif; letter-spacing: 2px; font-weight: 600; }
.card-info { padding: 10px 12px; }
.info-head { display: flex; justify-content: space-between; align-items: center; gap: 6px; font-size: 12px; }
.info-right { display: flex; align-items: center; gap: 6px; }
.anim-tag { font-size: 10px; font-family: var(--font-mono); color: var(--accent); background: var(--accent-soft); padding: 1px 6px; border-radius: 4px; }
.btn-exp { font-size: 10px; padding: 1px 6px; border-radius: 4px; border: 1px solid var(--border-subtle); background: transparent; color: var(--text-secondary); cursor: pointer; }
.btn-exp:hover { border-color: var(--accent); color: var(--accent); }
.card-info p { margin: 5px 0 0; font-size: 11px; color: var(--text-secondary); line-height: 1.45; }
</style>
