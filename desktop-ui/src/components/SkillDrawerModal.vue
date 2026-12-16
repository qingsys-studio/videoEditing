<script setup lang="ts">
import { ref } from "vue";
import { studioApi, type FxStyleItem, type SkillsPayload } from "../api/studio";

defineProps<{
  visible: boolean;
  skills: SkillsPayload | null;
  activeNarrativeId: string;
  activeFxId: string;
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "select-narrative", styleId: string): void;
  (e: "select-fx", fxStyleId: string): void;
  (e: "create-fx", payload: Record<string, unknown>): void;
  (e: "skills-changed", message: string): void;
}>();

const activeTab = ref<"fx" | "narrative" | "create">("fx");
const inspectingFx = ref<FxStyleItem | null>(null);
const fileInputRef = ref<HTMLInputElement | null>(null);
const importMsg = ref("");

const newId = ref("");
const newName = ref("");
const newTags = ref("tech, custom");
const newSummary = ref("");
const newBg = ref("#1A263C");
const newAccent = ref("#38BDF8");
const newSecondary = ref("#818CF8");
const newGeometry = ref("terrain_radar");
const newDamping = ref(16);
const newStiffness = ref(100);
const newMarkdown = ref("");

function submitCustomFx() {
  if (!newId.value.trim()) return;
  emit("create-fx", {
    id: newId.value.trim(),
    display_name: newName.value.trim() || newId.value.trim(),
    domain_tags: newTags.value,
    summary: newSummary.value.trim(),
    bg: newBg.value,
    accent: newAccent.value,
    secondary: newSecondary.value,
    bg_geometry: newGeometry.value,
    damping: Number(newDamping.value),
    stiffness: Number(newStiffness.value),
    skill_markdown: newMarkdown.value.trim() || undefined,
  });
  activeTab.value = "fx";
  newId.value = "";
  newName.value = "";
  newSummary.value = "";
  newMarkdown.value = "";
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
    importMsg.value = `导出失败：${(err as Error).message}`;
  }
}

function triggerImportFile() {
  fileInputRef.value?.click();
}

async function handleImportFileChange(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  importMsg.value = "";
  try {
    if (file.name.toLowerCase().endsWith(".zip")) {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      const res = await studioApi.importFxStyle({ zip_base64: btoa(bin) });
      emit("skills-changed", `已导入 ZIP 风格包：${res.fx_style.display_name}`);
    } else {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const res = await studioApi.importFxStyle({ package: parsed });
      emit("skills-changed", `已导入 JSON 风格包：${res.fx_style.display_name}`);
    }
  } catch (err) {
    importMsg.value = `导入失败：${(err as Error).message}`;
  } finally {
    input.value = "";
  }
}
</script>

<template>
  <div v-if="visible" class="modal-backdrop" @click.self="emit('close')">
    <div class="modal-drawer">
      <header class="drawer-header">
        <div>
          <h2>Skill 风格库管理中心</h2>
          <p>浏览导演语法规范、一键导出/导入标准 FX Skill 包，或新建自定义领域风格</p>
        </div>
        <button class="btn-close" @click="emit('close')">✕</button>
      </header>

      <nav class="drawer-tabs">
        <button :class="{ active: activeTab === 'fx' }" @click="activeTab = 'fx'">
          场景特效风格库 ({{ skills?.fx_styles?.length || 0 }})
        </button>
        <button :class="{ active: activeTab === 'narrative' }" @click="activeTab = 'narrative'">
          叙事剪辑风格 ({{ skills?.narrative_styles?.length || 0 }})
        </button>
        <button :class="{ active: activeTab === 'create' }" @click="activeTab = 'create'">
          + 新建自定义 FX 风格
        </button>

        <div class="tab-spacer" />
        <input
          ref="fileInputRef"
          type="file"
          accept=".json,.zip"
          style="display: none"
          @change="handleImportFileChange"
        />
        <button class="btn-import" @click="triggerImportFile">↑ 导入 Skill (.json/.zip)</button>
      </nav>

      <div v-if="importMsg" class="import-err">{{ importMsg }}</div>

      <div class="drawer-body">
        <!-- FX 风格列表 + 导演语法详情面板 -->
        <div v-if="activeTab === 'fx'" class="fx-layout">
          <div class="fx-grid">
            <div
              class="fx-card"
              :class="{ selected: activeFxId === 'auto' }"
              @click="emit('select-fx', 'auto')"
            >
              <div class="fx-card-top">
                <strong>Auto · AI 智能推理选型</strong>
                <span class="badge-auto">推荐</span>
              </div>
              <p>综合项目背景、全部素材视觉识意与导演对话要求，自主推理最契合的主风格与单镜混搭。</p>
            </div>

            <div
              v-for="fx in skills?.fx_styles || []"
              :key="fx.id"
              class="fx-card"
              :class="{ selected: activeFxId === fx.id, inspecting: inspectingFx?.id === fx.id }"
              @click="inspectingFx = fx"
            >
              <div class="fx-card-top">
                <strong>{{ fx.display_name }}</strong>
                <div class="palette-dots">
                  <span :style="{ background: fx.preset?.palette?.bg || '#1a263c' }" />
                  <span :style="{ background: fx.preset?.palette?.accent || '#38bdf8' }" />
                  <span :style="{ background: fx.preset?.palette?.secondary || '#818cf8' }" />
                </div>
              </div>
              <div class="fx-id">{{ fx.id }}</div>
              <p>{{ fx.summary }}</p>
              <div class="fx-actions">
                <button class="btn-tiny" @click.stop="emit('select-fx', fx.id)">设为当前风格</button>
                <button class="btn-tiny ghost" @click="handleExportFx(fx, $event)">↓ 导出 JSON</button>
              </div>
            </div>
          </div>

          <!-- 选中风格包的导演语法完整预览 -->
          <div v-if="inspectingFx" class="grammar-panel">
            <div class="grammar-head">
              <div>
                <h3>{{ inspectingFx.display_name }}</h3>
                <span class="fx-id">{{ inspectingFx.id }}</span>
              </div>
              <button class="btn-tiny" @click="emit('select-fx', inspectingFx.id)">启用此风格</button>
            </div>

            <div v-if="inspectingFx.preset?.when_to_use?.length" class="g-block">
              <div class="g-title">适用题材 (when_to_use)</div>
              <ul>
                <li v-for="(it, idx) in inspectingFx.preset.when_to_use" :key="idx">{{ it }}</li>
              </ul>
            </div>

            <div v-if="inspectingFx.preset?.anti_patterns?.length" class="g-block">
              <div class="g-title warn">禁用反模式 (anti_patterns)</div>
              <ul>
                <li v-for="(it, idx) in inspectingFx.preset.anti_patterns" :key="idx">{{ it }}</li>
              </ul>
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
                <div class="recipe-name">
                  {{ r.name }}
                  <span>{{ r.stage_container }} · {{ r.camera_rig }}</span>
                </div>
                <div class="recipe-desc">{{ r.recipe }}</div>
              </div>
            </div>
          </div>
        </div>

        <!-- 叙事风格列表 -->
        <div v-else-if="activeTab === 'narrative'" class="narrative-list">
          <div
            v-for="st in skills?.narrative_styles || []"
            :key="st.style_id"
            class="narrative-card"
            :class="{ selected: activeNarrativeId === st.style_id }"
            @click="emit('select-narrative', st.style_id)"
          >
            <div class="fx-card-top">
              <strong>{{ st.display_name }}</strong>
              <span class="fx-id">{{ st.style_id }}</span>
            </div>
            <p>{{ st.core_feeling || "标准 L2 叙事剪辑风格契约" }}</p>
            <div class="fx-meta">
              <span>来源: {{ st.source_kind }}</span>
              <span v-if="st.typical_duration_hint">典型时长: {{ st.typical_duration_hint }}</span>
            </div>
          </div>
        </div>

        <!-- 新建自定义 FX 风格 -->
        <div v-else class="create-form">
          <div class="form-row">
            <label>
              风格 ID (小写英文/数字/中划线)
              <input v-model="newId" placeholder="例如 neon-medical-lab" />
            </label>
            <label>
              显示名称
              <input v-model="newName" placeholder="例如 医疗生命科学 · 透视光影" />
            </label>
          </div>
          <div class="form-row">
            <label>
              领域标签 (逗号分隔)
              <input v-model="newTags" />
            </label>
            <label>
              背景三维几何体
              <select v-model="newGeometry">
                <option value="terrain_radar">terrain_radar (线框地形雷达)</option>
                <option value="cad_blueprint_grid">cad_blueprint_grid (工业 CAD 蓝图)</option>
                <option value="warm_organic_ribbons">warm_organic_ribbons (温暖有机飘带)</option>
                <option value="playful_blocks">playful_blocks (趣味积木块阵)</option>
                <option value="anime_speed_lines">anime_speed_lines (二次元放射速度线)</option>
                <option value="voxel_arcade_grid">voxel_arcade_grid (体素街机矩阵)</option>
              </select>
            </label>
          </div>
          <div class="form-row colors">
            <label>底色 <input v-model="newBg" type="color" /></label>
            <label>主强调色 <input v-model="newAccent" type="color" /></label>
            <label>副强调色 <input v-model="newSecondary" type="color" /></label>
            <label>阻尼 damping <input v-model.number="newDamping" type="number" /></label>
            <label>刚度 stiffness <input v-model.number="newStiffness" type="number" /></label>
          </div>
          <label class="full-col">
            风格一句话摘要
            <input v-model="newSummary" placeholder="描述该风格的核心光影与视觉隐喻" />
          </label>
          <label class="full-col">
            视觉隐喻词典 (fx-skill.md，可选)
            <textarea v-model="newMarkdown" rows="5" placeholder="# FX Style 说明..." />
          </label>
          <button class="btn-save" :disabled="!newId.trim()" @click="submitCustomFx">
            保存到 fx-library 并立即可用
          </button>
        </div>
      </div>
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
  justify-content: center;
  align-items: center;
  z-index: 120;
}

.modal-drawer {
  width: min(1020px, 94vw);
  max-height: 86vh;
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
}

.drawer-header {
  padding: 16px 20px;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  border-bottom: 1px solid var(--border-subtle);
}

.drawer-header h2 {
  margin: 0;
  font-size: 16px;
}

.drawer-header p {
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

.drawer-tabs {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  border-bottom: 1px solid var(--border-subtle);
}

.drawer-tabs button {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  padding: 6px 12px;
  border-radius: var(--radius-sm);
  font-size: 12px;
  font-weight: 600;
}

.drawer-tabs button.active {
  color: var(--accent);
  border-color: var(--border-strong);
  background: var(--accent-soft);
}

.tab-spacer {
  flex: 1;
}

.btn-import {
  color: var(--success) !important;
  border-color: rgba(16, 185, 129, 0.4) !important;
  background: rgba(16, 185, 129, 0.12) !important;
}

.import-err {
  padding: 8px 20px;
  font-size: 12px;
  color: #fecaca;
  background: rgba(239, 68, 68, 0.16);
}

.drawer-body {
  padding: 16px 20px;
  overflow-y: auto;
  flex: 1;
}

.fx-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 14px;
  align-items: start;
}

.fx-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.fx-card,
.narrative-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 11px;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}

.fx-card:hover,
.narrative-card:hover {
  background: var(--bg-card-hover);
}

.fx-card.selected,
.narrative-card.selected {
  border-color: var(--accent);
  box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35);
}

.fx-card.inspecting {
  border-color: rgba(129, 140, 248, 0.75);
}

.fx-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.fx-card p,
.narrative-card p {
  margin: 6px 0 8px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.45;
}

.fx-id {
  font-size: 10px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  margin-top: 2px;
}

.fx-actions {
  display: flex;
  justify-content: space-between;
  gap: 6px;
  margin-top: 8px;
}

.btn-tiny {
  padding: 4px 8px;
  font-size: 11px;
  border-radius: 4px;
  border: 1px solid var(--border-strong);
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}

.btn-tiny.ghost {
  border-color: var(--border-subtle);
  background: var(--bg-input);
  color: var(--text-secondary);
}

.grammar-panel {
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.grammar-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  border-bottom: 1px solid var(--border-subtle);
  padding-bottom: 8px;
}

.grammar-head h3 {
  margin: 0;
  font-size: 14px;
}

.g-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.g-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
}

.g-title.warn {
  color: var(--warning);
}

.g-block ul {
  margin: 0;
  padding-left: 16px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.5;
}

.g-kv {
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.45;
}

.recipe-box {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  padding: 7px 9px;
}

.recipe-name {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-primary);
}

.recipe-name span {
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--accent);
}

.recipe-desc {
  margin-top: 4px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.4;
}

.fx-meta {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--text-muted);
}

.palette-dots {
  display: flex;
  gap: 4px;
}

.palette-dots span {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.28);
}

.badge-auto {
  font-size: 10px;
  font-weight: 700;
  color: #ecfdf5;
  background: var(--success);
  padding: 2px 6px;
  border-radius: 999px;
}

.narrative-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.create-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.form-row.colors {
  grid-template-columns: repeat(5, minmax(0, 1fr));
}

.create-form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--text-secondary);
}

.create-form input,
.create-form select,
.create-form textarea {
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 7px 10px;
  font-size: 12px;
}

.btn-save {
  align-self: flex-start;
  padding: 9px 18px;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--accent);
  color: #09111f;
  font-weight: 700;
  font-size: 13px;
}
</style>
