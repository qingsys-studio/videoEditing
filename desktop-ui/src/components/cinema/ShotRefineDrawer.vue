<script setup lang="ts">
import { ref } from "vue";
import { resolveApiUrl } from "../../api/studio";

export interface CinemaShotInfo {
  shot_id: string;
  cinema_grammar?: {
    shot_size?: string;
    camera_move?: string;
    cut_logic?: string;
    rack_focus?: string;
    foreground_prop?: string;
    motion_blur_strength?: number;
    director_intent?: string;
  };
  compiled_directives?: {
    translation_explain?: string[];
  };
}

const props = defineProps<{
  shot: CinemaShotInfo;
}>();

const emit = defineEmits<{
  (e: "refined", message: string): void;
}>();

const instruction = ref("");
const busy = ref(false);
const feedback = ref("");

async function submitRefine(rerender: boolean) {
  if (!instruction.value.trim()) return;
  busy.value = true;
  feedback.value = "";
  try {
    const res = await fetch(resolveApiUrl("/api/pipeline/refine-shot"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        shot_id: props.shot.shot_id,
        instruction: instruction.value.trim(),
        rerender,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
    feedback.value = rerender ? "已精修电影语法并启动单镜重渲！" : "已更新该镜电影语法与程序转译参数！";
    instruction.value = "";
    emit("refined", feedback.value);
  } catch (err) {
    feedback.value = `精调失败：${(err as Error).message}`;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="refine-box">
    <div v-if="shot.cinema_grammar" class="grammar-chips">
      <span class="g-chip">景别: {{ shot.cinema_grammar.shot_size || "MS" }}</span>
      <span class="g-chip">运镜: {{ shot.cinema_grammar.camera_move || "dolly_in" }}</span>
      <span class="g-chip">剪辑: {{ shot.cinema_grammar.cut_logic || "match_cut" }}</span>
      <span class="g-chip">模糊: {{ shot.cinema_grammar.motion_blur_strength ?? 0 }}px</span>
      <span v-if="shot.cinema_grammar.rack_focus && shot.cinema_grammar.rack_focus !== 'none'" class="g-chip">
        拉焦: {{ shot.cinema_grammar.rack_focus }}
      </span>
    </div>

    <ul v-if="shot.compiled_directives?.translation_explain?.length" class="explain-list">
      <li v-for="(line, i) in shot.compiled_directives.translation_explain" :key="i">{{ line }}</li>
    </ul>

    <div class="refine-stack">
      <input
        v-model="instruction"
        placeholder="输入修改要求（如：缩短到2秒、换暖白手稿、加强动感）"
        :disabled="busy"
        @keydown.enter="submitRefine(false)"
      />
      <div class="quick-tags">
        <button
          v-for="tag in ['节奏加快 0.5 秒', '换暖白手稿风', '加强动态模糊', '改成慢推深焦']"
          :key="tag"
          type="button"
          class="q-tag"
          @click="instruction = tag"
        >
          + {{ tag }}
        </button>
      </div>
      <div class="refine-btns">
        <button
          type="button"
          class="btn-ref"
          :disabled="busy || !instruction.trim()"
          :title="!instruction.trim() ? '请先在上方输入或点选修改要求' : '仅更新参数，稍后统一渲染'"
          @click="submitRefine(false)"
        >
          {{ busy ? "更新中..." : "仅改参数" }}
        </button>
        <button
          type="button"
          class="btn-ref primary"
          :disabled="busy || !instruction.trim()"
          :title="!instruction.trim() ? '请先在上方输入或点选修改要求' : '保存修改并立即单独重渲这一段'"
          @click="submitRefine(true)"
        >
          精修并重渲本镜
        </button>
      </div>
    </div>
    <div v-if="feedback" class="fb-line">{{ feedback }}</div>
  </div>
</template>

<style scoped>
.refine-box { margin-top: 8px; padding: 9px 11px; border-radius: 8px; background: rgba(2, 6, 23, 0.52); border: 1px solid rgba(56, 189, 248, 0.24); display: flex; flex-direction: column; gap: 7px; }
.grammar-chips { display: flex; flex-wrap: wrap; gap: 5px; }
.g-chip { font-size: 10.5px; font-family: var(--font-mono); padding: 2px 7px; border-radius: 4px; background: rgba(56, 189, 248, 0.14); color: #7dd3fc; }
.explain-list { margin: 0; padding-left: 16px; font-size: 11px; color: var(--text-secondary); line-height: 1.5; }
.refine-stack { display: flex; flex-direction: column; gap: 6px; width: 100%; }
.refine-stack input { width: 100%; box-sizing: border-box; padding: 6px 9px; border-radius: 5px; border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-primary); font-size: 11.5px; }
.quick-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.q-tag { padding: 2px 6px; border-radius: 4px; border: 1px solid rgba(148, 163, 184, 0.25); background: rgba(15, 23, 42, 0.55); color: #94a3b8; font-size: 10px; cursor: pointer; }
.q-tag:hover { border-color: var(--accent); color: #e2e8f0; }
.refine-btns { display: grid; grid-template-columns: 1fr 1.3fr; gap: 6px; width: 100%; }
.btn-ref { padding: 6px 8px; border-radius: 5px; border: 1px solid var(--border-strong); background: transparent; color: var(--text-primary); font-size: 11px; cursor: pointer; white-space: nowrap; text-align: center; }
.btn-ref.primary { background: var(--accent); border-color: var(--accent); color: #04131f; font-weight: 800; }
.btn-ref:disabled { opacity: 0.5; cursor: not-allowed; }
.fb-line { font-size: 11px; color: var(--success); }
</style>
