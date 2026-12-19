import React from "react";
import { AbsoluteFill } from "remotion";
import { Scene3DStage } from "./craft3d/Scene3DStage.js";
import { resolve2DParadigm } from "./paradigms/registry.js";
import { TransitionCurtain2D } from "./paradigms/TransitionCurtain2D.js";
import { SubtitleOverlay2D } from "./subtitles/SubtitleOverlay2D.js";
import type { ShotSpecInput } from "./types.js";

export const MotionComposition: React.FC<ShotSpecInput> = (spec) => {
  const Paradigm2D = resolve2DParadigm(spec.motion_spec?.stage_container);
  const sceneNode = Paradigm2D ? <Paradigm2D spec={spec} /> : <Scene3DStage spec={spec} />;

  return (
    <AbsoluteFill>
      {sceneNode}
      <TransitionCurtain2D spec={spec} />
      <SubtitleOverlay2D spec={spec} />
    </AbsoluteFill>
  );
};
