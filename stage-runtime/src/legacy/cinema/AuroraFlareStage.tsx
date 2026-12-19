/**
 * 殿堂级电影造景 4：北极极光立体帷幕 + 电影变形镜头水平炫光（AuroraFlareStage）
 * - 原生高解析度 GLSL 体积北极极光（翡翠绿 -> 电光青 -> 紫罗兰真实波动帷幕）+ 繁星银河；
 * - 电影变形镜头经典水平蓝金炫光（Anamorphic Lens Flare）随 BGM 鼓点闪耀；
 * - 打破相框：支持“全屏无边框柔光融图”或“极光电影金句”，质感通透丝滑！
 */

import React, { useEffect, useRef } from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, type ParadigmSceneProps } from "../paradigms/types.js";

const VERT = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() { v_uv = a_pos * 0.5 + 0.5; gl_Position = vec4(a_pos, 0.0, 1.0); }
`;

const FRAG_AURORA = `
precision highp float;
varying vec2 v_uv;
uniform float u_time;
uniform float u_beat;
uniform vec2 u_res;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
             mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  mat2 m = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 4; i++) { v += a * noise(p); p = m * p * 2.02; a *= 0.5; }
  return v;
}

void main() {
  vec2 uv = v_uv;
  vec2 p = (uv - 0.5) * vec2(u_res.x / max(1.0, u_res.y), 1.0);
  float t = u_time * 0.35;

  // 深邃极夜苍穹渐变
  vec3 col = mix(vec3(0.04, 0.07, 0.14), vec3(0.02, 0.04, 0.09), uv.y);

  // 璀璨细密繁星（细胞哈希锐利点状星光）
  vec2 sg = p * 26.0;
  vec2 sid = floor(sg);
  vec2 sf = fract(sg) - 0.5;
  float sh = hash(sid);
  float star = sh > 0.88 ? smoothstep(0.09, 0.0, length(sf - (vec2(hash(sid + 9.1), hash(sid + 27.3)) - 0.5) * 0.6)) * (0.6 + 0.4 * sin(u_time * 3.5 + sh * 40.0)) : 0.0;
  col += vec3(0.88, 0.95, 1.0) * star * smoothstep(0.18, 0.55, uv.y) * 1.1;

  // 三层立体北极极光帷幕
  vec3 aurora = vec3(0.0);
  for (int i = 0; i < 3; i++) {
    float fi = float(i);
    float ribbonY = 0.34 + fi * 0.12 + sin(p.x * (1.8 + fi * 0.6) + t * (0.9 + fi * 0.25)) * 0.11;
    float curtain = fbm(vec2(p.x * (2.6 + fi) - t * 0.4, uv.y * 1.4 + fi * 3.1));
    float band = exp(-pow(abs(uv.y - ribbonY - curtain * 0.14), 1.35) * (14.0 - fi * 2.0));
    float rays = 0.55 + 0.45 * sin(p.x * 28.0 + curtain * 9.0 - t * 2.5);
    vec3 cLow = vec3(0.08, 0.92, 0.62);
    vec3 cMid = vec3(0.14, 0.68, 1.0);
    vec3 cTop = vec3(0.66, 0.28, 0.96);
    vec3 aCol = mix(cLow, cMid, smoothstep(0.28, 0.58, uv.y));
    aCol = mix(aCol, cTop, smoothstep(0.55, 0.85, uv.y));
    aurora += aCol * band * rays * (0.48 + u_beat * 0.28);
  }
  col += aurora;

  // 电影变形镜头水平蓝金炫光（Anamorphic Lens Flare）
  float flareY = 0.48 + sin(t * 0.6) * 0.05;
  float hStreak = exp(-abs(uv.y - flareY) * 38.0) * exp(-abs(p.x) * 1.35);
  float coreGlow = exp(-length(vec2(p.x, uv.y - flareY)) * 6.5);
  col += vec3(0.35, 0.82, 1.0) * hStreak * (0.55 + u_beat * 0.65);
  col += vec3(1.0, 0.94, 0.82) * coreGlow * (0.35 + u_beat * 0.45);

  // 底部极光冰湖镜面倒影
  if (uv.y < 0.24) {
    float refl = smoothstep(0.24, 0.0, uv.y);
    float ripple = sin(uv.y * 160.0 - u_time * 5.0) * 0.025;
    col = mix(col, aurora * 0.65 + vec3(0.08, 0.16, 0.24) + ripple, refl * 0.72);
  }

  gl_FragColor = vec4(clamp(col, 0.065, 1.0), 1.0);
}
`;

export const AuroraFlareStage: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "极光炫影 · 视界无界");
  const subline = String(props.subline || "VOLUMETRIC AURORA // ANAMORPHIC LENS FLARE");
  const urls = extractScreenshotUrls(spec);
  const beatPulse = computeBeatPulse(frame, fps, spec);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const glRef = useRef<{ gl: WebGLRenderingContext; prog: WebGLProgram; uTime: WebGLUniformLocation | null; uBeat: WebGLUniformLocation | null; uRes: WebGLUniformLocation | null } | null>(null);
  const rw = Math.round(width * 0.9);
  const rh = Math.round(height * 0.9);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (!glRef.current) {
      const gl = (canvas.getContext("webgl", { preserveDrawingBuffer: true }) || canvas.getContext("experimental-webgl", { preserveDrawingBuffer: true })) as WebGLRenderingContext | null;
      if (!gl) return;
      const comp = (t: number, s: string) => { const sh = gl.createShader(t)!; gl.shaderSource(sh, s); gl.compileShader(sh); return sh; };
      const prog = gl.createProgram()!;
      gl.attachShader(prog, comp(gl.VERTEX_SHADER, VERT));
      gl.attachShader(prog, comp(gl.FRAGMENT_SHADER, FRAG_AURORA));
      gl.linkProgram(prog);
      gl.useProgram(prog);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, "a_pos");
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      glRef.current = {
        gl,
        prog,
        uTime: gl.getUniformLocation(prog, "u_time"),
        uBeat: gl.getUniformLocation(prog, "u_beat"),
        uRes: gl.getUniformLocation(prog, "u_res"),
      };
    }
    const st = glRef.current;
    st.gl.viewport(0, 0, rw, rh);
    st.gl.useProgram(st.prog);
    st.gl.uniform1f(st.uTime, frame / Math.max(1, fps));
    st.gl.uniform1f(st.uBeat, beatPulse);
    st.gl.uniform2f(st.uRes, rw, rh);
    st.gl.drawArrays(st.gl.TRIANGLES, 0, 6);
  }, [frame, fps, beatPulse, rw, rh]);

  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 95 } });
  const hasBlendMedia = Boolean(props.blend_media && urls[0]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#050A14", overflow: "hidden", fontFamily: FONT_SANS }}>
      <canvas ref={canvasRef} width={rw} height={rh} style={{ width: "100%", height: "100%", display: "block" }} />

      {/* 可选：无硬边框径向柔化沉浸融图（彻底告别死板矩形相框！） */}
      {hasBlendMedia ? (
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            opacity: enter * 0.92,
            transform: `scale(${interpolate(enter, [0, 1], [1.06, 1])})`,
            WebkitMaskImage: "radial-gradient(ellipse 52% 46% at 50% 48%, rgba(0,0,0,1) 34%, rgba(0,0,0,0.55) 62%, rgba(0,0,0,0) 88%)",
            maskImage: "radial-gradient(ellipse 52% 46% at 50% 48%, rgba(0,0,0,1) 34%, rgba(0,0,0,0.55) 62%, rgba(0,0,0,0) 88%)",
            pointerEvents: "none",
          }}
        >
          <img src={urls[0]} style={{ width: "86%", height: "78%", objectFit: "cover" }} />
        </div>
      ) : null}

      {/* 电影级通透大字压图 */}
      <div
        style={{
          position: "absolute",
          top: hasBlendMedia ? height * 0.08 : height * 0.34,
          left: 0,
          right: 0,
          textAlign: "center",
          opacity: enter,
          transform: `scale(${1 + beatPulse * 0.025})`,
          pointerEvents: "none",
          zIndex: 6,
        }}
      >
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#67E8F9", letterSpacing: 4, fontWeight: 700 }}>{subline}</div>
        <div
          style={{
            marginTop: 10,
            fontSize: Math.round(height * 0.074),
            fontWeight: 900,
            color: "#FFFFFF",
            letterSpacing: 6,
            textShadow: "0 0 38px rgba(34,211,238,0.75), 0 6px 26px rgba(0,0,0,0.85)",
          }}
        >
          {headline}
        </div>
      </div>
    </AbsoluteFill>
  );
};
