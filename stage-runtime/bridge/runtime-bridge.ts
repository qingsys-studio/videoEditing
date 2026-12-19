import { flushAllR3FScenes, runFrameTicks, waitForPendingRenders } from "./remotion-shim";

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
      runFrameTicks(0);
      flushAllR3FScenes();
      await nextAnimationFrame();
      return { ok: true, ...dims };
    },
    async renderAt(timeSec: number) {
      // WP2 严格同步 3 步协议：
      // 1) 同步提交 DOM/字幕层 React 状态并等待异步门控归零；
      // 2) 命令式同步更新全部 3D 实体与相机矩阵（零 useEffect 滞后）；
      // 3) 显式触发 scene.updateMatrixWorld + gl.render + 等待 GPU 冲刷。
      const res = hooks.applyTime(timeSec);
      await waitForPendingRenders(8000);
      runFrameTicks(timeSec);
      flushAllR3FScenes();
      await nextAnimationFrame();
      return { ok: true, ...res };
    },
  };
}
