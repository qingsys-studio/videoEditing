import { flushAllR3FScenes, waitForPendingRenders } from "./remotion-shim";

export interface StageLoadSpec {
  sceneKind?: "spike_hybrid" | "spike_3d" | "spike_dom" | "world_spec" | "legacy_shot";
  width?: number;
  height?: number;
  fps?: number;
  durationInFrames?: number;
  title?: string;
  subtitle?: string;
  worldSpec?: Record<string, unknown>;
  shotSpec?: Record<string, unknown>;
}

export interface ClipForgeBridgeAPI {
  ready: boolean;
  loadScene: (spec: StageLoadSpec, assetBaseUrl?: string) => Promise<{ ok: boolean; width: number; height: number; fps: number }>;
  renderAt: (timeSec: number) => Promise<{ ok: boolean; frame: number; timeSec: number }>;
}

declare global {
  interface Window {
    __clipforge?: ClipForgeBridgeAPI;
  }
}

export interface RuntimeControllerHooks {
  applyScene: (spec: StageLoadSpec, assetBaseUrl: string) => { width: number; height: number; fps: number };
  applyTime: (timeSec: number) => { frame: number; timeSec: number };
}

function nextAnimationFrame(): Promise<void> {
  return new Promise((resolve) => window.requestAnimationFrame(() => resolve()));
}

export function installClipForgeBridge(hooks: RuntimeControllerHooks): void {
  window.__clipforge = {
    ready: true,
    async loadScene(spec: StageLoadSpec, assetBaseUrl = "") {
      const dims = hooks.applyScene(spec, assetBaseUrl);
      if (document.fonts && document.fonts.ready) {
        await document.fonts.ready;
      }
      await waitForPendingRenders(8000);
      await nextAnimationFrame();
      flushAllR3FScenes();
      await nextAnimationFrame();
      return { ok: true, ...dims };
    },
    async renderAt(timeSec: number) {
      const res = hooks.applyTime(timeSec);
      await waitForPendingRenders(8000);
      flushAllR3FScenes();
      await nextAnimationFrame();
      return { ok: true, ...res };
    },
  };
}
