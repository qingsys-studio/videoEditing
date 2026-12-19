import React, { createContext, useContext, useEffect, useMemo, useRef } from "react";
import { Canvas, useThree } from "@react-three/fiber";

export interface VideoConfig {
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  id: string;
}

interface FrameContextValue {
  frame: number;
  config: VideoConfig;
  assetBaseUrl: string;
}

const DEFAULT_CONFIG: VideoConfig = {
  width: 1920,
  height: 1080,
  fps: 30,
  durationInFrames: 90,
  id: "clipforge-stage",
};

const FrameContext = createContext<FrameContextValue>({
  frame: 0,
  config: DEFAULT_CONFIG,
  assetBaseUrl: "",
});

// ===== 全局异步门控（delayRender / continueRender）与 R3F 手动推进注册表 =====
let nextDelayHandle = 1;
const pendingDelayHandles = new Set<number>();
const delayWaiters: Array<() => void> = [];
const r3fFlushers = new Set<() => void>();
const frameTickCallbacks = new Set<(timeSec: number) => void>();

export function registerFrameTick(cb: (timeSec: number) => void): () => void {
  frameTickCallbacks.add(cb);
  return () => {
    frameTickCallbacks.delete(cb);
  };
}

export function runFrameTicks(timeSec: number): void {
  frameTickCallbacks.forEach((cb) => {
    try {
      cb(timeSec);
    } catch {
      // ignore disposed tick handler
    }
  });
}

export function delayRender(_label?: string): number {
  const id = nextDelayHandle++;
  pendingDelayHandles.add(id);
  return id;
}

export function continueRender(handle: number): void {
  pendingDelayHandles.delete(handle);
  if (pendingDelayHandles.size === 0 && delayWaiters.length > 0) {
    const waiters = delayWaiters.splice(0, delayWaiters.length);
    waiters.forEach((fn) => fn());
  }
}

export function waitForPendingRenders(timeoutMs = 8000): Promise<void> {
  if (pendingDelayHandles.size === 0) {
    return Promise.resolve();
  }
  return new Promise<void>((resolve) => {
    const timer = window.setTimeout(() => {
      pendingDelayHandles.clear();
      resolve();
    }, timeoutMs);
    delayWaiters.push(() => {
      window.clearTimeout(timer);
      resolve();
    });
  });
}

export function registerR3FFlusher(fn: () => void): () => void {
  r3fFlushers.add(fn);
  return () => {
    r3fFlushers.delete(fn);
  };
}

export function flushAllR3FScenes(): void {
  r3fFlushers.forEach((fn) => {
    try {
      fn();
    } catch {
      // ignore disposed context
    }
  });
}

export const StageFrameProvider: React.FC<{
  frame: number;
  config: VideoConfig;
  assetBaseUrl: string;
  children: React.ReactNode;
}> = ({ frame, config, assetBaseUrl, children }) => {
  const value = useMemo(() => ({ frame, config, assetBaseUrl }), [frame, config, assetBaseUrl]);
  return <FrameContext.Provider value={value}>{children}</FrameContext.Provider>;
};

export function useCurrentFrame(): number {
  return useContext(FrameContext).frame;
}

export function useVideoConfig(): VideoConfig {
  return useContext(FrameContext).config;
}

export function staticFile(relPath: string): string {
  const clean = relPath.replace(/^\/+/, "");
  return `./${clean}`;
}

export const Composition: React.FC<Record<string, unknown>> = () => null;

export function registerRoot(_comp: React.ComponentType): void {
  // no-op in static ClipForge Stage Runtime
}

export const Easing = {
  linear: (t: number) => t,
  ease: (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
  inOut: (fn: (t: number) => number) => (t: number) =>
    t < 0.5 ? fn(2 * t) / 2 : 1 - fn(2 * (1 - t)) / 2,
  out: (fn: (t: number) => number) => (t: number) => 1 - fn(1 - t),
  cubic: (t: number) => t * t * t,
  quad: (t: number) => t * t,
};

export interface InterpolateOptions {
  extrapolateLeft?: "extend" | "clamp" | "identity";
  extrapolateRight?: "extend" | "clamp" | "identity";
  easing?: (t: number) => number;
}

export function interpolate(
  input: number,
  inputRange: readonly number[],
  outputRange: readonly number[],
  options?: InterpolateOptions
): number {
  const n = Math.min(inputRange.length, outputRange.length);
  if (n < 2) return outputRange[0] ?? 0;

  const extL = options?.extrapolateLeft ?? "extend";
  const extR = options?.extrapolateRight ?? "extend";
  const ease = options?.easing ?? Easing.linear;

  if (input <= inputRange[0]) {
    if (extL === "clamp") return outputRange[0];
    if (extL === "identity") return input;
  }
  if (input >= inputRange[n - 1]) {
    if (extR === "clamp") return outputRange[n - 1];
    if (extR === "identity") return input;
  }

  let seg = n - 2;
  for (let i = 0; i < n - 1; i++) {
    if (input <= inputRange[i + 1]) {
      seg = i;
      break;
    }
  }
  const inMin = inputRange[seg];
  const inMax = inputRange[seg + 1];
  const outMin = outputRange[seg];
  const outMax = outputRange[seg + 1];
  if (inMax === inMin) return outMax;

  const progress = (input - inMin) / (inMax - inMin);
  const eased = ease(progress);
  return outMin + eased * (outMax - outMin);
}

export interface SpringArgs {
  frame: number;
  fps: number;
  from?: number;
  to?: number;
  delay?: number;
  config?: {
    damping?: number;
    mass?: number;
    stiffness?: number;
    overshootClamping?: boolean;
  };
}

export function spring(args: SpringArgs): number {
  const from = args.from ?? 0;
  const to = args.to ?? 1;
  const delay = args.delay ?? 0;
  const localFrame = args.frame - delay;
  if (localFrame <= 0) return from;

  const damping = args.config?.damping ?? 10;
  const mass = Math.max(0.01, args.config?.mass ?? 1);
  const stiffness = Math.max(0.01, args.config?.stiffness ?? 100);
  const clampOvershoot = args.config?.overshootClamping ?? false;

  const t = localFrame / Math.max(1, args.fps);
  const w0 = Math.sqrt(stiffness / mass);
  const zeta = damping / (2 * Math.sqrt(stiffness * mass));

  let value: number;
  if (zeta < 1) {
    const wd = w0 * Math.sqrt(1 - zeta * zeta);
    value = 1 - Math.exp(-zeta * w0 * t) * (Math.cos(wd * t) + (zeta * w0 / wd) * Math.sin(wd * t));
  } else {
    value = 1 - Math.exp(-w0 * t) * (1 + w0 * t);
  }
  if (clampOvershoot) {
    value = Math.min(1, Math.max(0, value));
  }
  return from + (to - from) * value;
}

export const AbsoluteFill: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({
  style,
  children,
  ...rest
}) => (
  <div
    {...rest}
    style={{
      position: "absolute",
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      width: "100%",
      height: "100%",
      display: "flex",
      flexDirection: "column",
      ...style,
    }}
  >
    {children}
  </div>
);

export const Sequence: React.FC<{
  from?: number;
  durationInFrames?: number;
  children: React.ReactNode;
}> = ({ from = 0, durationInFrames = Infinity, children }) => {
  const ctx = useContext(FrameContext);
  const localFrame = ctx.frame - from;
  if (localFrame < 0 || localFrame >= durationInFrames) {
    return null;
  }
  return (
    <StageFrameProvider frame={localFrame} config={ctx.config} assetBaseUrl={ctx.assetBaseUrl}>
      {children}
    </StageFrameProvider>
  );
};

export const Img: React.FC<React.ImgHTMLAttributes<HTMLImageElement>> = ({ src, ...rest }) => {
  const handleRef = useRef<number | null>(null);
  useEffect(() => {
    if (!src) return;
    let active = true;
    const h = delayRender(`img:${src}`);
    handleRef.current = h;
    const probe = new Image();
    probe.crossOrigin = "anonymous";
    probe.src = src;
    const finish = () => {
      if (active && handleRef.current !== null) {
        continueRender(handleRef.current);
        handleRef.current = null;
      }
    };
    if (typeof probe.decode === "function") {
      probe.decode().then(finish).catch(finish);
    } else {
      probe.onload = finish;
      probe.onerror = finish;
    }
    return () => {
      active = false;
      finish();
    };
  }, [src]);

  return <img src={src} decoding="sync" {...rest} />;
};

const R3FDemandSyncDriver: React.FC = () => {
  const { gl, scene, camera, invalidate } = useThree();
  useEffect(() => {
    const flush = () => {
      invalidate();
      gl.render(scene, camera);
    };
    r3fFlushers.add(flush);
    flush();
    return () => {
      r3fFlushers.delete(flush);
    };
  }, [gl, scene, camera, invalidate]);
  return null;
};

export const ThreeCanvas: React.FC<{
  width?: number;
  height?: number;
  camera?: Record<string, unknown>;
  shadows?: boolean;
  antialias?: boolean;
  dpr?: number;
  pixelated?: boolean;
  style?: React.CSSProperties;
  children?: React.ReactNode;
}> = ({ width, height, camera, shadows = true, antialias = true, dpr = 1, pixelated = false, style, children }) => {
  const cfg = useVideoConfig();
  const w = width ?? cfg.width;
  const h = height ?? cfg.height;
  return (
    <div style={{ width: w, height: h, position: "relative", ...style }}>
      <Canvas
        frameloop="demand"
        dpr={dpr}
        shadows={shadows}
        camera={camera as never}
        gl={{
          antialias,
          alpha: true,
          preserveDrawingBuffer: true,
          powerPreference: "high-performance",
        }}
        style={{
          width: "100%",
          height: "100%",
          display: "block",
          imageRendering: pixelated ? "pixelated" : "auto",
        }}
      >
        <R3FDemandSyncDriver />
        {children}
      </Canvas>
    </div>
  );
};
