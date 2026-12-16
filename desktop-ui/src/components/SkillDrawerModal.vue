<script setup lang="ts">
import { ref, watch } from "vue";
import {
  studioApi,
  type FxStyleItem,
  type NarrativeStyleFileItem,
  type SkillsPayload,
} from "../api/studio";

const props = defineProps<{
  visible: boolean;
  skills: SkillsPayload | null;
  activeNarrativeId: string;
  activeFxStyles: string[];
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "select-narrative", styleId: string): void;
  (e: "select-fx-styles", fxStyles: string[]): void;
  (e: "create-fx", payload: Record<string, unknown>): void;
  (e: "skills-changed", message: string): void;
}>();

const activeTab = ref<"fx" | "narrative" | "create">("fx");
const inspectingFx = ref<FxStyleItem | null>(null);
const selectedFxDraft = ref<string[]>(["auto"]);

const fxImportInputRef = ref<HTMLInputElement | null>(null);
const narImportInputRef = ref<HTMLInputElement | null>(null);
const statusBanner = ref<{ kind: "ok" | "err"; text: string } | null>(null);

// 叙事风格双栏编辑状态
const editingStyleId = ref("");
const narrativeFiles = ref<NarrativeStyleFileItem[]>([]);
const activeFileRel = ref("");
const activeFileContent = ref("");
const loadingFiles = ref(false);
const savingFile = ref(false);

// 新建自定义 FX 风格表单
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

watch(
  () => [props.visible, props.activeFxStyles],
  () => {
    if (props.visible) {
      statusBanner.value = null;
      selectedFxDraft.value =
        props.activeFxStyles && props.activeFxStyles.length ? [...props.activeFxStyles] : ["auto"];
      if (activeTab.value === "narrative" && !editingStyleId.value && props.activeNarrativeId) {
        loadNarrativeFiles(props.activeNarrativeId);
      }
    }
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
  statusBanner.value = {
    kind: "ok",
    text: `已应用特效风格组合：${selectedFxDraft.value.join(" + ")}`,
  };
}

async function loadNarrativeFiles(styleId: string) {
  editingStyleId.value = styleId;
  loadingFiles.value = true;
  statusBanner.value = null;
  try {
    const res = await studioApi.getNarrativeStyleFiles(styleId);
    narrativeFiles.value = res.files || [];
    if (narrativeFiles.value.length) {
      selectNarrativeFile(narrativeFiles.value[0]);
    } else {
      activeFileRel.value = "";
      activeFileContent.value = "";
    }
  } catch (err) {
    statusBanner.value = { kind: "err", text: `加载风格文件失败：${(err as Error).message}` };
  } finally {
    loadingFiles.value = false;
  }
}

function selectNarrativeFile(f: NarrativeStyleFileItem) {
  activeFileRel.value = f.rel_path;
  activeFileContent.value = f.content;
}

async function saveNarrativeFile() {
  if (!editingStyleId.value || !activeFileRel.value) return;
  savingFile.value = true;
  statusBanner.value = null;
  try {
    await studioApi.saveNarrativeStyleFile(
      editingStyleId.value,
      activeFileRel.value,
      activeFileContent.value
    );
    const target = narrativeFiles.value.find((x) => x.rel_path === activeFileRel.value);
    if (target) target.content = activeFileContent.value;
    statusBanner.value = { kind: "ok", text: `已保存 ${editingStyleId.value}/${activeFileRel.value}` };
    emit("skills-changed", `已更新叙事风格文件 ${activeFileRel.value}`);
  } catch (err) {
    statusBanner.value = { kind: "err", text: `保存失败：${(err as Error).message}` };
  } finally {
    savingFile.value = false;
  }
}

async function handleExportNarrativeZip(styleId: string) {
  try {
    const res = await studioApi.exportNarrativeStyleZip(styleId);
    const bin = atob(res.zip_base64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    const blob = new Blob([arr], { type: "application/zip" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = res.filename;
    a.click();
    URL.revokeObjectURL(url);
    emit("skills-changed", `已导出叙事风格包：${res.filename}`);
  } catch (err) {
    statusBanner.value = { kind: "err", text: `导出失败：${(err as Error).message}` };
  }
}

async function handleImportNarrativeZip(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  statusBanner.value = null;
  try {
    const buf = await file.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    const res = await studioApi.importNarrativeStyleZip(btoa(bin));
    emit("skills-changed", `已导入叙事风格包：${res.style_id}`);
    await loadNarrativeFiles(res.style_id);
  } catch (err) {
    statusBanner.value = { kind: "err", text: `导入叙事风格失败：${(err as Error).message}` };
  } finally {
    input.value = "";
  }
}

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
    statusBanner.value = { kind: "err", text: `导出失败：${(err as Error).message}` };
  }
}

async function handleImportFxFile(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  statusBanner.value = null;
  try {
    if (file.name.toLowerCase().endsWith(".zip")) {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      const res = await studioApi.importFxStyle({ zip_base64: btoa(bin) });
      emit("skills-changed", `已导入 ZIP 特效风格：${res.fx_style.display_name}`);
    } else {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const res = await studioApi.importFxStyle({ package: parsed });
      emit("skills-changed", `已导入 JSON 特效风格：${res.fx_style.display_name}`);
    }
  } catch (err) {
    statusBanner.value = { kind: "err", text: `导入失败：${(err as Error).message}` };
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
          <p>支持 FX 特效多选混搭、导演语法预览、叙事风格在线编辑以及标准包导入导出</p>
        </div>
        <button class="btn-close" @click="emit('close')">✕</button>
      </header>

      <nav class="drawer-tabs">
        <button :class="{ active: activeTab === 'fx' }" @click="activeTab = 'fx'">
          场景特效风格库 ({{ skills?.fx_styles?.length || 0 }})
        </button>
        <button
          :class="{ active: activeTab === 'narrative' }"
          @click="
            activeTab = 'narrative';
            if (!editingStyleId && activeNarrativeId) loadNarrativeFiles(activeNarrativeId);
          "
        >
          叙事剪辑风格 ({{ skills?.narrative_styles?.length || 0 }})
        </button>
        <button :class="{ active: activeTab === 'create' }" @click="activeTab = 'create'">
          + 新建自定义 FX 风格
        </button>

        <div class="tab-spacer" />
        <input ref="fxImportInputRef" type="file" accept=".json,.zip" style="display: none" @change="handleImportFxFile" />
        <input ref="narImportInputRef" type="file" accept=".zip" style="display: none" @change="handleImportNarrativeZip" />
        <button v-if="activeTab === 'fx'" class="btn-import" @click="fxImportInputRef?.click()">
          ↑ 导入 FX Skill (.json/.zip)
        </button>
        <button v-if="activeTab === 'narrative'" class="btn-import" @click="narImportInputRef?.click()">
          ↑ 导入叙事风格 (.zip)
        </button>
      </nav>

      <div v-if="statusBanner" class="status-banner" :class="statusBanner.kind">
        {{ statusBanner.text }}
      </div>

      <div class="drawer-body">
        <!-- 1. FX 风格多选混搭 + 导演语法详情 -->
        <div v-if="activeTab === 'fx'" class="fx-tab-wrap">
          <div class="fx-apply-bar">
            <span>
              当前勾选：<strong>{{ selectedFxDraft.join(" + ") }}</strong>
            </span>
            <button class="btn-apply-fx" @click="applySelectedFxStyles">
              应用已选特效风格组合
            </button>
          </div>

          <div class="fx-layout">
            <div class="fx-grid">
              <div
                class="fx-card"
                :class="{ selected: isFxSelected('auto') }"
                @click="toggleFxSelection('auto')"
              >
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
                v-for="fx in skills?.fx_styles || []"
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
        </div>

        <!-- 2. 叙事剪辑风格双栏浏览与在线编辑 -->
        <div v-else-if="activeTab === 'narrative'" class="narrative-split">
          <div class="nar-left">
            <div
              v-for="st in skills?.narrative_styles || []"
              :key="st.style_id"
              class="nar-style-item"
              :class="{ active: editingStyleId === st.style_id }"
              @click="loadNarrativeFiles(st.style_id)"
            >
              <div class="nar-style-top">
                <strong>{{ st.display_name }}</strong>
                <span v-if="activeNarrativeId === st.style_id" class="active-dot">当前激活</span>
              </div>
              <div class="fx-id">{{ st.style_id }}</div>
              <div class="nar-style-btns">
                <button class="btn-tiny" @click.stop="emit('select-narrative', st.style_id)">设为当前</button>
                <button class="btn-tiny ghost" @click.stop="handleExportNarrativeZip(st.style_id)">↓ 导出 ZIP</button>
              </div>
            </div>

            <div v-if="narrativeFiles.length" class="file-tree">
              <div class="tree-title">内部契约文件 ({{ narrativeFiles.length }})</div>
              <button
                v-for="f in narrativeFiles"
                :key="f.rel_path"
                class="file-item"
                :class="{ active: activeFileRel === f.rel_path }"
                @click="selectNarrativeFile(f)"
              >
                {{ f.rel_path }}
              </button>
            </div>
          </div>

          <div class="nar-right">
            <div class="editor-head">
              <span class="mono">{{ editingStyleId }} / {{ activeFileRel || "请选择左侧文件" }}</span>
              <button
                class="btn-apply-fx"
                :disabled="!activeFileRel || savingFile"
                @click="saveNarrativeFile"
              >
                {{ savingFile ? "校验并保存中..." : "保存文件（YAML 自动校验）" }}
              </button>
            </div>
            <div v-if="loadingFiles" class="loading-tip">正在读取风格契约文件...</div>
            <textarea
              v-else
              v-model="activeFileContent"
              class="code-editor"
              spellcheck="false"
              placeholder="选择左侧叙事风格及其内部文件以在线查看与编辑..."
            />
          </div>
        </div>

        <!-- 3. 新建自定义 FX 风格 -->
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
  width: min(1080px, 95vw);
  height: min(86vh, 780px);
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
}

.drawer-header {
  padding: 14px 20px;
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

.status-banner {
  padding: 7px 20px;
  font-size: 12px;
}

.status-banner.ok {
  background: rgba(16, 185, 129, 0.14);
  color: var(--success);
}

.status-banner.err {
  background: rgba(239, 68, 68, 0.16);
  color: #fecaca;
}

.drawer-body {
  padding: 14px 20px;
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}

.fx-tab-wrap {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.fx-apply-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  font-size: 12px;
}

.btn-apply-fx {
  padding: 6px 14px;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--accent);
  color: #081221;
  font-weight: 700;
  font-size: 12px;
}

.btn-apply-fx:disabled {
  opacity: 0.45;
  cursor: not-allowed;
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

.fx-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 11px;
  cursor: pointer;
}

.fx-card:hover {
  background: var(--bg-card-hover);
}

.fx-card.selected {
  border-color: var(--accent);
  box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35);
}

.fx-card.inspecting {
  border-color: rgba(129, 140, 248, 0.8);
}

.fx-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.chk-label {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}

.fx-card p {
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

/* 叙事风格双栏编辑器 */
.narrative-split {
  display: grid;
  grid-template-columns: 290px minmax(0, 1fr);
  gap: 14px;
  height: 100%;
  min-height: 480px;
}

.nar-left {
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
  padding-right: 4px;
}

.nar-style-item {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 10px;
  cursor: pointer;
}

.nar-style-item.active {
  border-color: var(--accent);
  background: var(--bg-card-hover);
}

.nar-style-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}

.active-dot {
  font-size: 10px;
  color: var(--success);
  font-weight: 700;
}

.nar-style-btns {
  margin-top: 8px;
  display: flex;
  gap: 6px;
}

.file-tree {
  margin-top: 6px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.tree-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.file-item {
  text-align: left;
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 5px 8px;
  border-radius: 4px;
}

.file-item:hover {
  background: var(--bg-card);
  color: var(--text-primary);
}

.file-item.active {
  background: var(--accent-soft);
  border-color: var(--border-strong);
  color: var(--accent);
}

.nar-right {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 0;
}

.editor-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.mono {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--accent);
}

.code-editor {
  flex: 1;
  min-height: 420px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 12px;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
  resize: none;
}

.loading-tip {
  font-size: 12px;
  color: var(--text-muted);
  padding: 20px;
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
