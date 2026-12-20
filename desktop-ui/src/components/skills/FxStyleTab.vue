<script setup lang="ts">
import { ref, watch } from "vue";
import { studioApi, type FxStyleItem } from "../../api/studio";

const props = defineProps<{
  fxStyles: FxStyleItem[];
  activeFxStyles: string[];
}>();

const emit = defineEmits<{
  (e: "select-fx-styles", fxStyles: string[]): void;
  (e: "status", payload: { kind: "ok" | "err"; text: string }): void;
  (e: "skills-changed", message: string): void;
}>();

const inspectingFx = ref<FxStyleItem | null>(null);
const selectedFxDraft = ref<string[]>(["auto"]);

watch(
  () => props.activeFxStyles,
  (val) => {
    selectedFxDraft.value = val && val.length ? [...val] : ["auto"];
  },
  { immediate: true, deep: true }
);

function isFxSelected(id: string): boolean {
  return selectedFxDraft.value.includes(id);
}

function toggleFxSelection(id: string) {
  if (id === "auto") {
    selectedFxDraft.value = ["auto"];
    return;
  }
  const cur = selectedFxDraft.value.filter((x) => x !== "auto");
  if (cur.includes(id)) {
    const next = cur.filter((x) => x !== id);
    selectedFxDraft.value = next.length ? next : ["auto"];
  } else {
    selectedFxDraft.value = [...cur, id];
  }
}

function applySelectedFxStyles() {
  emit("select-fx-styles", [...selectedFxDraft.value]);
  emit("status", { kind: "ok", text: `已应用特效风格组合：${selectedFxDraft.value.join(" + ")}` });
}

async function handleExportFx(fx: FxStyleItem, ev: Event) {
  ev.stopPropagation();
  try {
    const pkg = await studioApi.exportFxStyle(fx.id);
    const blob = new Blob([JSON.stringify(pkg, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${fx.id}.fx-skill.json`;
    a.click();
    URL.revokeObjectURL(url);
    emit("skills-changed", `已导出 FX Skill：${fx.id}.fx-skill.json`);
  } catch (err) {
    emit("status", { kind: "err", text: `导出失败：${(err as Error).message}` });
  }
}
</script>

<template>
  <div class="fx-tab-wrap">
    <div class="fx-apply-bar">
      <span>当前勾选：<strong>{{ selectedFxDraft.join(" + ") }}</strong></span>
      <button class="btn-apply-fx" @click="applySelectedFxStyles">应用已选特效风格组合</button>
    </div>

    <div class="fx-layout">
      <div class="fx-grid">
        <div class="fx-card" :class="{ selected: isFxSelected('auto') }" @click="toggleFxSelection('auto')">
          <div class="fx-card-top">
            <label class="chk-label" @click.stop>
              <input type="checkbox" :checked="isFxSelected('auto')" @change="toggleFxSelection('auto')" />
              <strong>Auto · AI 自主推理选型</strong>
            </label>
            <span class="badge-auto">推荐</span>
          </div>
          <p>综合项目背景、全部素材视觉识意与对话要求，由 AI 自主决定主风格与单镜混搭。</p>
        </div>

        <div
          v-for="fx in fxStyles"
          :key="fx.id"
          class="fx-card"
          :class="{ selected: isFxSelected(fx.id), inspecting: inspectingFx?.id === fx.id }"
          @click="inspectingFx = fx"
        >
          <div class="fx-card-top">
            <label class="chk-label" @click.stop>
              <input type="checkbox" :checked="isFxSelected(fx.id)" @change="toggleFxSelection(fx.id)" />
              <strong>{{ fx.display_name }}</strong>
            </label>
            <div class="palette-dots">
              <span :style="{ background: fx.preset?.palette?.bg || '#1a263c' }" />
              <span :style="{ background: fx.preset?.palette?.accent || '#38bdf8' }" />
              <span :style="{ background: fx.preset?.palette?.secondary || '#818cf8' }" />
            </div>
          </div>
          <div class="fx-id">{{ fx.id }}</div>
          <p>{{ fx.summary }}</p>
          <div class="fx-actions">
            <button class="btn-tiny" @click.stop="toggleFxSelection(fx.id)">
              {{ isFxSelected(fx.id) ? "✓ 已勾选混搭" : "+ 加入混搭" }}
            </button>
            <button class="btn-tiny ghost" @click="handleExportFx(fx, $event)">↓ 导出 JSON</button>
          </div>
        </div>
      </div>

      <div v-if="inspectingFx" class="grammar-panel">
        <div class="grammar-head">
          <div>
            <h3>{{ inspectingFx.display_name }}</h3>
            <span class="fx-id">{{ inspectingFx.id }}</span>
          </div>
          <button class="btn-tiny" @click="toggleFxSelection(inspectingFx.id)">
            {{ isFxSelected(inspectingFx.id) ? "取消勾选" : "勾选混搭" }}
          </button>
        </div>

        <div v-if="inspectingFx.preset?.when_to_use?.length" class="g-block">
          <div class="g-title">适用题材 (when_to_use)</div>
          <ul><li v-for="(it, idx) in inspectingFx.preset.when_to_use" :key="idx">{{ it }}</li></ul>
        </div>
        <div v-if="inspectingFx.preset?.anti_patterns?.length" class="g-block">
          <div class="g-title warn">禁用反模式 (anti_patterns)</div>
          <ul><li v-for="(it, idx) in inspectingFx.preset.anti_patterns" :key="idx">{{ it }}</li></ul>
        </div>
        <div v-if="inspectingFx.preset?.visual_grammar" class="g-block">
          <div class="g-title">视觉构图语法 (visual_grammar)</div>
          <div v-for="(val, k) in inspectingFx.preset.visual_grammar" :key="k" class="g-kv">
            <strong>{{ k }}：</strong>{{ val }}
          </div>
        </div>
        <div v-if="inspectingFx.preset?.camera_and_pacing" class="g-block">
          <div class="g-title">运镜与节奏 (camera_and_pacing)</div>
          <div class="g-kv">
            钩子 {{ inspectingFx.preset.camera_and_pacing.hook_duration_sec }}s · 均镜
            {{ inspectingFx.preset.camera_and_pacing.avg_shot_duration_sec }}s · 序列：
            {{ (inspectingFx.preset.camera_and_pacing.camera_sequence || []).join(" → ") }}
          </div>
        </div>
        <div v-if="inspectingFx.preset?.shot_recipes?.length" class="g-block">
          <div class="g-title">经典镜头范例 (shot_recipes)</div>
          <div v-for="(r, idx) in inspectingFx.preset.shot_recipes" :key="idx" class="recipe-box">
            <div class="recipe-name">{{ r.name }}<span>{{ r.stage_container }} · {{ r.camera_rig }}</span></div>
            <div class="recipe-desc">{{ r.recipe }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fx-tab-wrap { display: flex; flex-direction: column; gap: 12px; }
.fx-apply-bar { display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); font-size: 12px; }
.btn-apply-fx { padding: 6px 14px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #081221; font-weight: 700; font-size: 12px; }
.fx-layout { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 14px; align-items: start; }
.fx-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.fx-card { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 11px; cursor: pointer; }
.fx-card:hover { background: var(--bg-card-hover); }
.fx-card.selected { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35); }
.fx-card.inspecting { border-color: rgba(129, 140, 248, 0.8); }
.fx-card-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; font-size: 12px; }
.chk-label { display: flex; align-items: center; gap: 6px; cursor: pointer; }
.fx-card p { margin: 6px 0 8px; font-size: 11px; color: var(--text-secondary); line-height: 1.45; }
.fx-id { font-size: 10px; color: var(--text-muted); font-family: var(--font-mono); margin-top: 2px; }
.fx-actions { display: flex; justify-content: space-between; gap: 6px; margin-top: 8px; }
.btn-tiny { padding: 4px 8px; font-size: 11px; border-radius: 4px; border: 1px solid var(--border-strong); background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.btn-tiny.ghost { border-color: var(--border-subtle); background: var(--bg-input); color: var(--text-secondary); }
.grammar-panel { background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 14px; display: flex; flex-direction: column; gap: 10px; }
.grammar-head { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid var(--border-subtle); padding-bottom: 8px; }
.grammar-head h3 { margin: 0; font-size: 14px; }
.g-block { display: flex; flex-direction: column; gap: 4px; }
.g-title { font-size: 11px; font-weight: 700; color: var(--accent); }
.g-title.warn { color: var(--warning); }
.g-block ul { margin: 0; padding-left: 16px; font-size: 11px; color: var(--text-secondary); line-height: 1.5; }
.g-kv { font-size: 11px; color: var(--text-secondary); line-height: 1.45; }
.recipe-box { background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 7px 9px; }
.recipe-name { display: flex; justify-content: space-between; font-size: 11px; font-weight: 600; color: var(--text-primary); }
.recipe-name span { font-family: var(--font-mono); font-size: 10px; color: var(--accent); }
.recipe-desc { margin-top: 4px; font-size: 11px; color: var(--text-secondary); line-height: 1.4; }
.palette-dots { display: flex; gap: 4px; }
.palette-dots span { width: 11px; height: 11px; border-radius: 50%; border: 1px solid rgba(255, 255, 255, 0.28); }
.badge-auto { font-size: 10px; font-weight: 700; color: #ecfdf5; background: var(--success); padding: 2px 6px; border-radius: 999px; }
</style>
