<script setup lang="ts">
import { computed, ref } from "vue";
import type { VisualParadigmItem } from "../../services/assetLibraryApi";

const props = defineProps<{
  paradigms: VisualParadigmItem[];
  selectedIds: string[];
  workspaceOpened: boolean;
}>();

const emit = defineEmits<{
  (e: "update-selection", ids: string[]): void;
  (e: "export-asset", id: string): void;
}>();

const isAuto = computed(() => props.selectedIds.length === 0);
const activeCategory = ref<string>("all");
const searchQuery = ref<string>("");

const categories = [
  { id: "all", label: "全部" },
  { id: "3d", label: "3D 空间与体素生长" },
  { id: "ui", label: "2D 高清 UI 与演活" },
  { id: "editorial", label: "手稿与逻辑图解" },
  { id: "cinema", label: "电影光影与氛围" },
  { id: "playful", label: "潮玩与二次元" },
];

function classifyBlock(p: VisualParadigmItem): string {
  const id = p.paradigm_id.toLowerCase();
  if (id.includes("voxel_scene") || id.includes("globe") || id.includes("studio_pbr") || id.includes("corridor") || id.includes("voxel_world") || p.render_pipeline === "3d_spatial") return "3d";
  if (id.includes("roi") || id.includes("crisp") || id.includes("popout") || id.includes("split_scan")) return "ui";
  if (id.includes("paper") || id.includes("diagram") || id.includes("collage") || id.includes("infinite") || id.includes("data_story")) return "editorial";
  if (id.includes("blackhole") || id.includes("rain") || id.includes("snow") || id.includes("aurora") || id.includes("laser") || id.includes("zen")) return "cinema";
  return "playful";
}

const filteredParadigms = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  return props.paradigms.filter((p) => {
    if (activeCategory.value !== "all" && classifyBlock(p) !== activeCategory.value) return false;
    if (!q) return true;
    return (
      p.display_name.toLowerCase().includes(q) ||
      p.summary.toLowerCase().includes(q) ||
      p.paradigm_id.toLowerCase().includes(q)
    );
  });
});

function countByCat(catId: string): number {
  if (catId === "all") return props.paradigms.length;
  return props.paradigms.filter((p) => classifyBlock(p) === catId).length;
}

function badgeMeta(p: VisualParadigmItem): { text: string; cls: string } {
  if (["blackhole_cinema", "rain_glass_bokeh", "snow_godrays_3d", "aurora_flare_cinema"].includes(p.paradigm_id)) {
    return { text: "殿堂级电影造景", cls: "shader" };
  }
  if (p.paradigm_id === "cinema_corridor_3d" || p.paradigm_id === "voxel_world_3d") {
    return { text: "真 3D 电影场景", cls: "shader" };
  }
  if (p.paradigm_id === "ui_popout_25d") {
    return { text: "2.5D 破屏交互", cls: "shader" };
  }
  if (p.paradigm_id === "laser_prism" || p.paradigm_id === "zen_ink") {
    return { text: "GLSL 电影级材质", cls: "shader" };
  }
  if (p.render_pipeline === "2d_crisp") {
    return { text: "2D 像素级锐利", cls: "crisp" };
  }
  return { text: "3D 空间隐喻", cls: "spatial" };
}

function toggleItem(id: string) {
  if (!props.workspaceOpened) return;
  const set = new Set(props.selectedIds);
  if (set.has(id)) {
    set.delete(id);
  } else {
    set.add(id);
  }
  emit("update-selection", Array.from(set));
}

function setAutoMode() {
  if (!props.workspaceOpened) return;
  emit("update-selection", []);
}
</script>

<template>
  <div class="blocks-wrap">
    <div class="mode-bar">
      <div class="mode-info">
        <strong>像点菜一样自由勾选画面积木</strong>
        <span>勾选哪几种，成片里就按幕混搭哪几种；不勾选则由 AI 导演根据内容自动搭配</span>
      </div>
      <button
        type="button"
        class="btn-auto"
        :class="{ active: isAuto }"
        :disabled="!workspaceOpened"
        @click="setAutoMode"
      >
        {{ isAuto ? "✓ 当前：AI 自动混搭" : "切回 AI 自动混搭" }}
      </button>
    </div>

    <div class="subcat-bar">
      <div class="subcat-tabs">
        <button
          v-for="cat in categories"
          :key="cat.id"
          type="button"
          class="subcat-pill"
          :class="{ active: activeCategory === cat.id }"
          @click="activeCategory = cat.id"
        >
          {{ cat.label }} ({{ countByCat(cat.id) }})
        </button>
      </div>
      <input
        v-model="searchQuery"
        type="text"
        class="subcat-search"
        placeholder="搜索画面积木..."
      />
    </div>

    <div class="block-grid">
      <button
        v-for="p in filteredParadigms"
        :key="p.paradigm_id"
        type="button"
        class="block-card"
        :class="{ selected: selectedIds.includes(p.paradigm_id) }"
        :disabled="!workspaceOpened"
        @click="toggleItem(p.paradigm_id)"
      >
        <div class="b-head">
          <div class="b-title-row">
            <span class="check-box">{{ selectedIds.includes(p.paradigm_id) ? "✓" : "" }}</span>
            <strong>{{ p.display_name }}</strong>
          </div>
          <span class="b-badge" :class="badgeMeta(p).cls">{{ badgeMeta(p).text }}</span>
        </div>
        <p class="b-desc">{{ p.summary }}</p>
        <div class="b-foot">
          <div class="b-tags">适合：{{ (p.best_for || []).join(" · ") }}</div>
          <span class="btn-exp" title="导出标准资产包" @click.stop="emit('export-asset', p.paradigm_id)">↓ 导出</span>
        </div>
      </button>
    </div>
  </div>
</template>

<style scoped>
.blocks-wrap { display: flex; flex-direction: column; gap: 12px; }
.mode-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: rgba(56, 189, 248, 0.08);
  border: 1px solid rgba(56, 189, 248, 0.28);
}
.mode-info { display: flex; flex-direction: column; gap: 2px; }
.mode-info strong { font-size: 13px; color: var(--text-primary); }
.mode-info span { font-size: 11.5px; color: var(--text-secondary); }
.btn-auto {
  padding: 6px 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}
.btn-auto.active { background: var(--accent); color: #04131f; border-color: var(--accent); }
.block-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.block-card {
  text-align: left;
  background: var(--bg-card);
  border: 1.5px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 12px;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s, transform 0.12s;
}
.block-card:hover:not(:disabled) { border-color: rgba(56, 189, 248, 0.55); transform: translateY(-1px); }
.block-card.selected {
  border-color: var(--accent);
  background: rgba(56, 189, 248, 0.12);
  box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.25);
}
.block-card:disabled { opacity: 0.6; cursor: not-allowed; }
.b-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.b-title-row { display: flex; align-items: center; gap: 7px; font-size: 13px; color: var(--text-primary); }
.check-box {
  width: 17px;
  height: 17px;
  border-radius: 4px;
  border: 1.5px solid var(--border-strong);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 900;
  flex-shrink: 0;
}
.block-card.selected .check-box { background: var(--accent); border-color: var(--accent); color: #04131f; }
.b-badge { font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; white-space: nowrap; }
.b-badge.shader { background: linear-gradient(90deg, rgba(168, 85, 247, 0.28), rgba(56, 189, 248, 0.28)); color: #e9d5ff; }
.b-badge.crisp { background: rgba(16, 185, 129, 0.18); color: var(--success); }
.b-badge.spatial { background: rgba(99, 102, 241, 0.2); color: #a5b4fc; }
.b-desc { margin: 7px 0 6px; font-size: 11.5px; color: var(--text-secondary); line-height: 1.48; }
.b-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.b-tags { font-size: 10.5px; color: var(--accent); }
.btn-exp { font-size: 10.5px; padding: 2px 7px; border-radius: 4px; border: 1px solid var(--border-subtle); color: var(--text-secondary); background: rgba(15, 23, 42, 0.5); white-space: nowrap; }
.btn-exp:hover { border-color: var(--accent); color: var(--accent); }
.subcat-bar { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 4px; }
.subcat-tabs { display: flex; flex-wrap: wrap; gap: 6px; }
.subcat-pill { padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border-subtle); background: var(--bg-card); color: var(--text-secondary); font-size: 11px; cursor: pointer; }
.subcat-pill.active { border-color: var(--accent); color: var(--accent); background: rgba(56, 189, 248, 0.12); font-weight: 700; }
.subcat-search { width: 170px; padding: 4px 9px; border-radius: 6px; border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-primary); font-size: 11.5px; outline: none; }
.subcat-search:focus { border-color: var(--accent); }
</style>
