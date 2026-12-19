/**
 * 3D 弧形多屏矩阵 / 前后景深瀑布流容器（MultiScreenCascade3D）。
 * 支持单镜同时展示 2~4 张关联产品截图，并按时间段依次弹簧前移聚焦高亮，
 * 彻底解决多素材展示不全的问题，全程零网页边框、全真 WebGL 空间景深。
 */

import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { SpatialScreen3D } from "./SpatialScreen3D.js";

export interface MultiScreenCascade3DProps {
  imageDataUrls: string[];
  accentColor?: string;
}

export const MultiScreenCascade3D: React.FC<MultiScreenCascade3DProps> = ({
  imageDataUrls,
  accentColor = "#38BDF8",
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const urls = imageDataUrls.length > 0 ? imageDataUrls.slice(0, 4) : [undefined];
  const count = urls.length;
  const framesPerFocus = Math.max(10, Math.floor(durationInFrames / count));
  const activeIdx = Math.min(count - 1, Math.floor(frame / framesPerFocus));

  return (
    <group>
      {urls.map((url, idx) => {
        const isActive = idx === activeIdx;
        const focusFrame = idx * framesPerFocus;
        const focusSpring = spring({
          frame: Math.max(0, frame - focusFrame),
          fps,
          config: { damping: 14, stiffness: 95, mass: 0.95 },
        });

        // 弧形景深排布：当前高亮屏前移居中，其余屏沿弧线退居两侧与后景
        const rel = idx - (count - 1) / 2;
        const baseX = rel * 2.55;
        const baseY = -Math.abs(rel) * 0.28 + 0.25;
        const baseZ = -Math.abs(rel) * 1.45 - 0.6;
        const baseRotY = -rel * 0.34;

        const targetX = isActive ? interpolate(focusSpring, [0, 1], [baseX, baseX * 0.25]) : baseX;
        const targetY = isActive ? interpolate(focusSpring, [0, 1], [baseY, 0.35]) : baseY;
        const targetZ = isActive ? interpolate(focusSpring, [0, 1], [baseZ, 0.85]) : baseZ - 0.35;
        const targetRotY = isActive ? interpolate(focusSpring, [0, 1], [baseRotY, baseRotY * 0.2]) : baseRotY;

        return (
          <SpatialScreen3D
            key={`cascade-${idx}`}
            imageDataUrl={url}
            accentColor={accentColor}
            width3d={isActive ? 4.2 : 3.55}
            height3d={isActive ? 2.48 : 2.1}
            showTelemetryLead={isActive}
            position={[targetX, targetY, targetZ]}
            rotation={[0.04, targetRotY, 0]}
          />
        );
      })}
    </group>
  );
};
