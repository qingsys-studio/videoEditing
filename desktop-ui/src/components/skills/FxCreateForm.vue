<script setup lang="ts">
import { ref } from "vue";

const emit = defineEmits<{
  (e: "create-fx", payload: Record<string, unknown>): void;
}>();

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
  newId.value = "";
  newName.value = "";
  newSummary.value = "";
  newMarkdown.value = "";
}
</script>

<template>
  <div class="create-form">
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
      <label>领域标签 (逗号分隔)<input v-model="newTags" /></label>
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
    <label>风格一句话摘要<input v-model="newSummary" placeholder="描述该风格的核心光影与视觉隐喻" /></label>
    <label>视觉隐喻词典 (fx-skill.md，可选)<textarea v-model="newMarkdown" rows="5" placeholder="# FX Style 说明..." /></label>
    <button class="btn-save" :disabled="!newId.trim()" @click="submitCustomFx">保存到 fx-library 并立即可用</button>
  </div>
</template>

<style scoped>
.create-form { display: flex; flex-direction: column; gap: 12px; }
.form-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.form-row.colors { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.create-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-secondary); }
.create-form input, .create-form select, .create-form textarea { background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 7px 10px; font-size: 12px; }
.btn-save { align-self: flex-start; padding: 9px 18px; border-radius: var(--radius-sm); border: none; background: var(--accent); color: #09111f; font-weight: 700; font-size: 13px; }
</style>
