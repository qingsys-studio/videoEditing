<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import { resolveApiUrl } from "../../api/studio";

const props = defineProps<{
  blueprint: Record<string, unknown> | null;
}>();

const iframeRef = ref<HTMLIFrameElement | null>(null);
const bridgeReady = ref(false);
const playing = ref(false);
const currentSec = ref(0);
let rafId: number | null = null;
let lastTickMs = 0;

interface BridgeHandle {
  ready?: boolean;
  loadScene?: (spec: Record<string, unknown>, baseUrl?: string) => Promise<unknown>;
  renderAt?: (t: number) => Promise<unknown>;
}

const stageUrl = computed(() => resolveApiUrl("/stage-runtime/index.html"));

const totalDurationSec = computed(() => {
  const bp = props.blueprint as { beats?: Array<{ shots?: Array<{ duration_sec?: number }> }> } | null;
  let total = 0;
  for (const b of bp?.beats || []) {
    for (const s of b.shots || []) {
      total += Math.max(0.5, Number(s.duration_sec) || 3);
    }
  }
  return total > 0 ? Math.round(total * 10) / 10 : 3.0;
});

function getBridge(): BridgeHandle | null {
  try {
    const w = iframeRef.value?.contentWindow as (Window & { __clipforge?: BridgeHandle }) | null;
    return w?.__clipforge ?? null;
  } catch {
    return null;
  }
}

async function syncSceneToIframe() {
  const b = getBridge();
  if (!b?.loadScene) return;
  bridgeReady.value = true;
  await b.loadScene(
    {
      sceneKind: "spike_hybrid",
      width: 1920,
      height: 1080,
      fps: 30,
      durationInFrames: Math.max(30, Math.round(totalDurationSec.value * 30)),
      title: String((props.blueprint as Record<string, unknown> | null)?.project_title || "ClipForge 实时舞台预览"),
      subtitle: "毫秒级实时拖拽预览 · 零 Remotion · 预览即成片",
    },
    resolveApiUrl("/api/media/stream")
  );
  await b.renderAt?.(currentSec.value);
}

function onIframeLoad() {
  window.setTimeout(() => {
    void syncSceneToIframe();
  }, 120);
}

async function seekTo(sec: number) {
  const clamped = Math.max(0, Math.min(totalDurationSec.value, sec));
  currentSec.value = Math.round(clamped * 1000) / 1000;
  const b = getBridge();
  if (b?.renderAt) {
    await b.renderAt(currentSec.value);
  }
}

function togglePlay() {
  playing.value = !playing.value;
  if (playing.value) {
    lastTickMs = performance.now();
    const step = (now: number) => {
      if (!playing.value) return;
      const dt = (now - lastTickMs) / 1000;
      lastTickMs = now;
      let next = currentSec.value + dt;
      if (next >= totalDurationSec.value) next = 0;
      void seekTo(next);
      rafId = window.requestAnimationFrame(step);
    };
    rafId = window.requestAnimationFrame(step);
  } else if (rafId !== null) {
    window.cancelAnimationFrame(rafId);
    rafId = null;
  }
}

watch(() => props.blueprint, () => {
  if (bridgeReady.value) void syncSceneToIframe();
});

onUnmounted(() => {
  if (rafId !== null) window.cancelAnimationFrame(rafId);
});
</script>

<template>
  <div class="stage-live-wrap">
    <div class="stage-viewport">
      <iframe ref="iframeRef" :src="stageUrl" class="stage-iframe" @load="onIframeLoad" />
    </div>
    <div class="scrub-bar">
      <button type="button" class="btn-play" @click="togglePlay">
        {{ playing ? "暂停" : "播放" }}
      </button>
      <input
        type="range"
        min="0"
        :max="totalDurationSec"
        step="0.033"
        :value="currentSec"
        class="scrub-slider"
        @input="seekTo(Number(($event.target as HTMLInputElement).value))"
      />
      <span class="time-readout">{{ currentSec.toFixed(2) }}s / {{ totalDurationSec.toFixed(1) }}s</span>
    </div>
  </div>
</template>

<style scoped>
.stage-live-wrap { display: flex; flex-direction: column; gap: 8px; }
.stage-viewport {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  border-radius: 10px;
  overflow: hidden;
  background: #0b0f17;
  border: 1px solid rgba(56, 189, 248, 0.25);
}
.stage-iframe {
  width: 1920px;
  height: 1080px;
  border: 0;
  transform-origin: top left;
  transform: scale(0.18);
  pointer-events: none;
}
.scrub-bar { display: flex; align-items: center; gap: 8px; }
.btn-play {
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid rgba(56, 189, 248, 0.4);
  background: rgba(56, 189, 248, 0.14);
  color: #e2e8f0;
  font-size: 12px;
  cursor: pointer;
}
.scrub-slider { flex: 1; accent-color: #38bdf8; }
.time-readout { font-size: 11px; color: #94a3b8; font-variant-numeric: tabular-nums; min-width: 84px; text-align: right; }
</style>
