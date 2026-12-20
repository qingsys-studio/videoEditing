<script setup lang="ts">
import { onMounted, ref } from "vue";
import { resolveApiUrl } from "../../api/studio";
import { fileToBase64 } from "../../services/assetLibraryApi";

export interface ThreeVaultItem {
  item_id: string;
  title: string;
  kind: "three_code" | "glb_model" | "builtin_ref";
  source: "builtin" | "user_imported";
  summary: string;
  techniques: string[];
  lighting_dna: string;
  camera_dna: string;
  moods: string[];
}

const props = defineProps<{
  selectedIds: string[];
  workspaceOpened: boolean;
}>();

const emit = defineEmits<{
  (e: "update-selection", ids: string[]): void;
  (e: "export-asset", id: string): void;
  (e: "status", payload: { kind: "ok" | "err"; text: string }): void;
}>();

const items = ref<ThreeVaultItem[]>([]);
const importing = ref(false);
const importTitle = ref("");
const importNotes = ref("");
const fileInputRef = ref<HTMLInputElement | null>(null);

async function loadVault() {
  try {
    const res = await fetch(resolveApiUrl("/api/three-vault"));
    const data = await res.json();
    items.value = Array.isArray(data?.items) ? data.items : [];
  } catch (err) {
    emit("status", { kind: "err", text: `加载 3D 仓库失败：${(err as Error).message}` });
  }
}

onMounted(loadVault);

function toggleSelect(id: string) {
  if (!props.workspaceOpened) return;
  const set = new Set(props.selectedIds);
  if (set.has(id)) set.delete(id);
  else set.add(id);
  emit("update-selection", Array.from(set));
}

async function handleFileImport(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0];
  if (!f) return;
  importing.value = true;
  try {
    const b64 = await fileToBase64(f);
    const resp = await fetch(resolveApiUrl("/api/three-vault/import"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: f.name,
        content_base64: b64,
        title: importTitle.value.trim(),
        notes: importNotes.value.trim(),
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data?.error || `HTTP ${resp.status}`);
    items.value = data.items || [];
    importTitle.value = "";
    importNotes.value = "";
    emit("status", { kind: "ok", text: `已导入 3D 灵感作品「${data.item?.title}」并自动提炼技法基因！` });
  } catch (err) {
    emit("status", { kind: "err", text: `导入失败：${(err as Error).message}` });
  } finally {
    importing.value = false;
    (ev.target as HTMLInputElement).value = "";
  }
}

async function handleDelete(item: ThreeVaultItem) {
  try {
    const resp = await fetch(resolveApiUrl("/api/three-vault/delete"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item_id: item.item_id }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data?.error || `HTTP ${resp.status}`);
    items.value = data.items || [];
    if (props.selectedIds.includes(item.item_id)) {
      emit("update-selection", props.selectedIds.filter((x) => x !== item.item_id));
    }
    emit("status", { kind: "ok", text: `已移除自定义 3D 灵感：${item.title}` });
  } catch (err) {
    emit("status", { kind: "err", text: `删除失败：${(err as Error).message}` });
  }
}
</script>

<template>
  <div class="vault-wrap">
    <input
      ref="fileInputRef"
      type="file"
      accept=".js,.mjs,.ts,.tsx,.glsl,.frag,.vert,.zip,.glb,.gltf,.hdr"
      style="display: none"
      @change="handleFileImport"
    />

    <section class="import-box">
      <div class="import-head">
        <div>
          <strong>🧊 导入优秀 Three.js 作品或 .glb 模型资产</strong>
          <p>导入后自动拆解光影、着色器与运镜技法基因，供 AI 导演融合创新（绝不机械照搬）</p>
        </div>
        <button type="button" class="btn-import" :disabled="importing" @click="fileInputRef?.click()">
          {{ importing ? "拆解技法中..." : "↑ 上传 Three.js / GLSL / GLB / ZIP" }}
        </button>
      </div>
      <div class="import-fields">
        <input v-model="importTitle" placeholder="可选：给作品起个名字（如：流体玻璃雕塑 / Codrops 粒子波）" />
        <input v-model="importNotes" placeholder="可选：告诉 AI 重点学习它的哪个亮点（如：只借鉴它的边缘光和镜头阻尼）" />
      </div>
    </section>

    <div class="vault-grid">
      <div
        v-for="it in items"
        :key="it.item_id"
        class="vault-card"
        :class="{ selected: selectedIds.includes(it.item_id) }"
        @click="toggleSelect(it.item_id)"
      >
        <div class="v-head">
          <div class="v-title-row">
            <span class="chk">{{ selectedIds.includes(it.item_id) ? "✓" : "" }}</span>
            <strong>{{ it.title }}</strong>
          </div>
          <div class="v-badges">
            <span class="badge" :class="it.source">{{ it.source === "builtin" ? "内置精选" : "用户导入" }}</span>
            <button type="button" class="btn-exp" title="导出标准 3D 资产包" @click.stop="emit('export-asset', it.item_id)">↓ 导出</button>
            <button
              v-if="it.source === 'user_imported'"
              type="button"
              class="btn-del"
              title="删除此导入项"
              @click.stop="handleDelete(it)"
            >
              删除
            </button>
          </div>
        </div>
        <p class="v-sum">{{ it.summary }}</p>
        <div class="v-techs">
          <span v-for="t in it.techniques" :key="t" class="tech-chip">{{ t }}</span>
        </div>
        <div class="v-dna">
          <span><strong>光影:</strong> {{ it.lighting_dna }}</span>
          <span><strong>运镜:</strong> {{ it.camera_dna }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.vault-wrap { display: flex; flex-direction: column; gap: 12px; }
.import-box { padding: 12px 14px; border-radius: var(--radius-md); background: rgba(168, 85, 247, 0.08); border: 1px solid rgba(168, 85, 247, 0.32); display: flex; flex-direction: column; gap: 8px; }
.import-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.import-head strong { font-size: 13px; color: var(--text-primary); }
.import-head p { margin: 2px 0 0; font-size: 11.5px; color: var(--text-secondary); }
.btn-import { padding: 7px 14px; border-radius: var(--radius-sm); border: none; background: linear-gradient(90deg, #38bdf8, #a855f7); color: #04131f; font-size: 12px; font-weight: 800; cursor: pointer; white-space: nowrap; }
.import-fields { display: grid; grid-template-columns: 1fr 1.4fr; gap: 8px; }
.import-fields input { padding: 6px 9px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-primary); font-size: 11.5px; }
.vault-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.vault-card { background: var(--bg-card); border: 1.5px solid var(--border-subtle); border-radius: var(--radius-md); padding: 12px; cursor: pointer; transition: border-color 0.15s, background 0.15s; }
.vault-card.selected { border-color: var(--accent); background: rgba(56, 189, 248, 0.1); }
.v-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.v-title-row { display: flex; align-items: center; gap: 7px; font-size: 13px; color: var(--text-primary); }
.chk { width: 16px; height: 16px; border-radius: 4px; border: 1.5px solid var(--border-strong); display: inline-flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 900; flex-shrink: 0; }
.vault-card.selected .chk { background: var(--accent); border-color: var(--accent); color: #04131f; }
.v-badges { display: flex; align-items: center; gap: 6px; }
.badge { font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; }
.badge.builtin { background: rgba(56, 189, 248, 0.16); color: #7dd3fc; }
.badge.user_imported { background: rgba(16, 185, 129, 0.18); color: #6ee7b7; }
.btn-del { border: 1px solid rgba(239, 68, 68, 0.4); background: transparent; color: #fca5a5; border-radius: 4px; padding: 1px 6px; font-size: 10px; cursor: pointer; }
.btn-exp { border: 1px solid var(--border-subtle); background: transparent; color: var(--text-secondary); border-radius: 4px; padding: 1px 6px; font-size: 10px; cursor: pointer; }
.btn-exp:hover { border-color: var(--accent); color: var(--accent); }
.v-sum { margin: 7px 0; font-size: 11.5px; color: var(--text-secondary); line-height: 1.45; }
.v-techs { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 7px; }
.tech-chip { font-size: 10px; font-family: var(--font-mono); padding: 2px 6px; border-radius: 4px; background: rgba(15, 23, 42, 0.8); border: 1px solid var(--border-subtle); color: #c4b5fd; }
.v-dna { display: flex; flex-direction: column; gap: 2px; font-size: 10.5px; color: var(--text-muted); }
.v-dna strong { color: var(--text-secondary); }
</style>
