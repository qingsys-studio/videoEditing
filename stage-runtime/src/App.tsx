import React, { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { AbsoluteFill, StageFrameProvider, VideoConfig } from "../bridge/remotion-shim";
import { StageLoadSpec, installClipForgeBridge } from "../bridge/runtime-bridge";
import { VoxelSpike3D } from "./stages/VoxelSpike3D";
import { DomOverlaySpike2D } from "./stages/DomOverlaySpike2D";
import { WorldSpecPayload, WorldSpecPlayer } from "./WorldSpecPlayer";
import { MotionComposition } from "./legacy/MotionComposition";
import type { ShotSpecInput } from "./legacy/types";

const DEFAULT_SPEC: StageLoadSpec = {
  sceneKind: "spike_hybrid",
  width: 1920,
  height: 1080,
  fps: 30,
  durationInFrames: 90,
  title: "离屏 WebView2 确定性步进渲染",
  subtitle: "零 Node.js · 零 Remotion · 1080P 锐利 DOM + Three.js 3D 完整同框合成",
};

export const App: React.FC = () => {
  const [spec, setSpec] = useState<StageLoadSpec>(DEFAULT_SPEC);
  const [assetBaseUrl, setAssetBaseUrl] = useState<string>("");
  const [frame, setFrame] = useState<number>(0);

  const config: VideoConfig = {
    width: spec.width ?? 1920,
    height: spec.height ?? 1080,
    fps: spec.fps ?? 30,
    durationInFrames: spec.durationInFrames ?? 90,
    id: spec.sceneKind ?? "spike_hybrid",
  };

  useEffect(() => {
    installClipForgeBridge({
      applyScene(nextSpec, baseUrl) {
        const merged: StageLoadSpec = { ...DEFAULT_SPEC, ...nextSpec };
        if (nextSpec.worldSpec && !nextSpec.sceneKind) {
          merged.sceneKind = "world_spec";
        } else if (nextSpec.shotSpec && !nextSpec.sceneKind) {
          merged.sceneKind = "legacy_shot";
        }
        flushSync(() => {
          setSpec(merged);
          setAssetBaseUrl(baseUrl);
          setFrame(0);
        });
        return {
          width: merged.width ?? 1920,
          height: merged.height ?? 1080,
          fps: merged.fps ?? 30,
        };
      },
      applyTime(timeSec) {
        const fps = spec.fps ?? 30;
        const nextFrame = Math.max(0, Math.round(timeSec * fps));
        flushSync(() => {
          setFrame(nextFrame);
        });
        return { frame: nextFrame, timeSec };
      },
    });
  }, [spec.fps]);

  const kind = spec.sceneKind ?? "spike_hybrid";

  return (
    <StageFrameProvider frame={frame} config={config} assetBaseUrl={assetBaseUrl}>
      <AbsoluteFill style={{ width: config.width, height: config.height, background: "#0b0f17", overflow: "hidden" }}>
        {kind === "world_spec" && spec.worldSpec && (
          <WorldSpecPlayer worldSpec={spec.worldSpec as unknown as WorldSpecPayload} assetBaseUrl={assetBaseUrl} />
        )}
        {kind === "legacy_shot" && spec.shotSpec && (
          <MotionComposition {...(spec.shotSpec as unknown as ShotSpecInput)} />
        )}
        {(kind === "spike_hybrid" || kind === "spike_3d") && <VoxelSpike3D />}
        {(kind === "spike_hybrid" || kind === "spike_dom") && (
          <DomOverlaySpike2D
            title={spec.title ?? DEFAULT_SPEC.title!}
            subtitle={spec.subtitle ?? DEFAULT_SPEC.subtitle!}
          />
        )}
      </AbsoluteFill>
    </StageFrameProvider>
  );
};
