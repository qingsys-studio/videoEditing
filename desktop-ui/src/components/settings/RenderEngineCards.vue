<script setup lang="ts">
defineProps<{
  builtinFfmpegReady: boolean;
  builtinBundled: boolean;
  msReady: boolean;
  msConfigPath: string;
  msCliDir: string;
  experimentalCustomTsx: boolean;
  desktopMode: boolean;
}>();

const emit = defineEmits<{
  (e: "update:msCliDir", val: string): void;
  (e: "update:experimentalCustomTsx", val: boolean): void;
  (e: "autodetect"): void;
  (e: "pickDir"): void;
}>();
</script>

<template>
  <div class="engine-cards">
    <div class="engine-card">
      <div class="engine-head">
        <strong>内置基础引擎（开箱即用）</strong>
        <span class="status-chip" :class="builtinFfmpegReady ? 'ok' : 'warn'">
          {{ builtinFfmpegReady ? "已就绪" : "未检测到" }}
        </span>
      </div>
      <p class="engine-desc">
        {{
          builtinBundled
            ? "已内置便携版 FFmpeg / FFprobe，支持全链路剪辑、字幕烧录与响度质检。"
            : "使用系统 FFmpeg / FFprobe，支持全链路剪辑与成片封装。"
        }}
      </p>
    </div>

    <div class="engine-card" :title="msConfigPath ? `配置文件：${msConfigPath}` : ''">
      <div class="engine-head">
        <strong>扩展渲染引擎（开发者按需配置）</strong>
        <span class="status-chip" :class="msReady ? 'ok' : 'muted'">
          {{ msReady ? "已就绪" : "未配置" }}
        </span>
      </div>
      <p class="engine-desc">
        MotionStudio (Remotion + Three.js 预编译 Scene DSL 引擎)，源码未变直接跳过冷编译秒级出片。
      </p>
      <div class="path-row">
        <input
          :value="msCliDir"
          type="text"
          placeholder="可选：MotionStudio 目录（留空将自动探测）"
          @input="emit('update:msCliDir', ($event.target as HTMLInputElement).value)"
        />
        <button type="button" class="btn-browse" @click="emit('autodetect')">自动探测</button>
        <button v-if="desktopMode" type="button" class="btn-browse" @click="emit('pickDir')">
          浏览目录
        </button>
      </div>

      <label class="exp-toggle">
        <input
          type="checkbox"
          :checked="experimentalCustomTsx"
          @change="emit('update:experimentalCustomTsx', ($event.target as HTMLInputElement).checked)"
        />
        <span>允许 AI 现场编写自定义 TSX（实验模式，默认关闭）</span>
      </label>
    </div>
  </div>
</template>

<style scoped>
.engine-cards {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.engine-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 12px;
}

.engine-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}

.engine-desc {
  margin: 5px 0 0;
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.45;
}

.status-chip {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.status-chip.ok {
  color: var(--success);
  background: rgba(16, 185, 129, 0.16);
  border: 1px solid rgba(16, 185, 129, 0.35);
}

.status-chip.warn {
  color: var(--warning);
  background: rgba(245, 158, 11, 0.16);
}

.status-chip.muted {
  color: var(--text-muted);
  background: rgba(148, 163, 184, 0.14);
}

.path-row {
  display: flex;
  gap: 8px;
  margin-top: 6px;
}

.path-row input {
  flex: 1;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 7px 10px;
  font-size: 12px;
}

.btn-browse {
  padding: 0 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-panel);
  color: var(--accent);
  font-size: 12px;
  font-weight: 600;
}

.exp-toggle {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  color: var(--text-secondary);
  cursor: pointer;
}
</style>
