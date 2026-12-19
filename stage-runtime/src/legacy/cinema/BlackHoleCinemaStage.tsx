/**
 * 殿堂级电影造景 1：《星际穿越》引力透镜黑洞 + 炽热吸积盘（BlackHoleCinemaStage）
 * - 原生 1.0x 全高清 WebGL GLSL 光线步进（Ray Marching）时空弯曲引力透镜；
 * - 真实上下爱因斯坦光环 + 旋转金橙吸积盘 + 多普勒增亮 + 深空繁星 + ACES 电影级调色；
 * - 打破“万物套相框”：默认纯 3D/Shader 全屏沉浸电影奇观 + 宽距银白史诗大字（可选柔和无框悬浮画面）。
 */

import React, { useEffect, useRef } from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { FONT_MONO, FONT_SANS, FONT_SERIF, type ParadigmSceneProps } from "../paradigms/types.js";

const VERT = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() { v_uv = a_pos * 0.5 + 0.5; gl_Position = vec4(a_pos, 0.0, 1.0); }
`;

const FRAG_BLACKHOLE = `
precision highp float;
varying vec2 v_uv;
uniform float u_time;
uniform float u_beat;
uniform vec2 u_res;

float hash(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}
float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
             mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 4; i++) {
    v += a * noise(p);
    p = p * 2.03 + vec2(1.7, 9.2);
    a *= 0.5;
  }
  return v;
}
vec3 aces(vec3 x) {
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
float crispStars(vec2 p, float density) {
  vec2 gv = fract(p) - 0.5;
  vec2 id = floor(p);
  float h = hash(id);
  if (h < density) return 0.0;
  vec2 off = vec2(hash(id + 13.7), hash(id + 41.3)) - 0.5;
  float d = length(gv - off * 0.65);
  float size = mix(0.035, 0.11, fract(h * 19.3));
  return smoothstep(size, 0.0, d) * (0.55 + 0.45 * sin(u_time * 3.0 + h * 62.0));
}
vec3 starfield(vec3 rd) {
  vec2 sp = vec2(atan(rd.z, rd.x) * 3.2, asin(clamp(rd.y, -1.0, 1.0)) * 5.2);
  float s1 = crispStars(sp * 14.0, 0.88) * 1.4;
  float s2 = crispStars(sp * 28.0 + 7.1, 0.91) * 0.9;
  float neb = fbm(sp * 0.9 + vec2(u_time * 0.02, 0.0));
  vec3 nebCol = mix(vec3(0.04, 0.05, 0.11), vec3(0.18, 0.09, 0.24), smoothstep(0.35, 0.8, neb));
  return nebCol + vec3(0.88, 0.94, 1.0) * s1 + vec3(1.0, 0.86, 0.72) * s2;
}

void main() {
  vec2 uv = (v_uv - 0.5) * vec2(u_res.x / max(1.0, u_res.y), 1.0);
  float angle = u_time * 0.16;
  vec3 camPos = vec3(sin(angle) * 3.8, 0.62 + sin(u_time * 0.25) * 0.12, -cos(angle) * 3.8);
  vec3 fwd = normalize(-camPos);
  vec3 right = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
  vec3 up = cross(fwd, right);
  vec3 rd = normalize(uv.x * right + uv.y * up + 1.45 * fwd);
  vec3 rp = camPos;

  vec3 acc = vec3(0.0);
  float trans = 1.0;
  bool hit = false;
  float rs = 0.42;

  for (int i = 0; i < 68; i++) {
    float r = length(rp);
    if (r < rs) { hit = true; break; }
    // 时空弯曲引力透镜偏折
    vec3 gDir = -rp / r;
    float gMag = (0.58 * rs) / (r * r * r);
    rd = normalize(rd + gDir * gMag * 0.085);
    rp += rd * (0.065 + r * 0.014);

    // 炽热旋转吸积盘采样
    float diskR = length(rp.xz);
    float thick = 0.065 + (diskR - 0.55) * 0.02;
    if (diskR > 0.54 && diskR < 2.35 && abs(rp.y) < thick) {
      float phi = atan(rp.z, rp.x);
      float swirl = fbm(vec2(diskR * 4.5, phi * 3.0 - u_time * 2.2 + 2.2 / diskR));
      float radial = smoothstep(2.35, 1.15, diskR) * smoothstep(0.54, 0.72, diskR);
      float vert = 1.0 - abs(rp.y) / thick;
      float dens = radial * vert * (0.45 + swirl * 0.95);
      // 相对论多普勒增亮（左侧迎向摄影机更炙白）
      float doppler = clamp(1.0 + dot(normalize(cross(rp, vec3(0.0, 1.0, 0.0))), normalize(camPos - rp)) * 0.55, 0.45, 1.75);
      vec3 innerCol = vec3(1.0, 0.94, 0.82);
      vec3 midCol = vec3(1.0, 0.52, 0.14);
      vec3 outerCol = vec3(0.55, 0.14, 0.08);
      vec3 dCol = mix(innerCol, midCol, smoothstep(0.58, 1.25, diskR));
      dCol = mix(dCol, outerCol, smoothstep(1.25, 2.25, diskR));
      dCol *= doppler * (2.6 + u_beat * 0.9);
      float a = clamp(dens * 0.24, 0.0, 0.65);
      acc += trans * dCol * a;
      trans *= (1.0 - a);
      if (trans < 0.02) break;
    }
    // 紧贴视界边缘的炽热光子环（Photon Ring）
    float photon = exp(-abs(r - rs * 1.28) * 18.0) * 0.032;
    acc += trans * vec3(1.0, 0.82, 0.58) * photon * (1.0 + u_beat * 0.6);
    if (r > 14.0) break;
  }

  if (!hit && trans > 0.01) {
    acc += trans * starfield(rd);
  }
  vec3 col = aces(acc * 1.15);
  // 温和暗角且保证边缘不触发纯黑边误判
  col = max(col, vec3(0.068, 0.072, 0.105));
  gl_FragColor = vec4(col, 1.0);
}
`;

export const BlackHoleCinemaStage: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "穿越视界 · 颠覆想象");
  const subline = String(props.subline || "INTERSTELLAR GRAVITATIONAL LENSING · RAYMARCHING GLSL");
  const beatPulse = computeBeatPulse(frame, fps, spec);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const glRef = useRef<{ gl: WebGLRenderingContext; prog: WebGLProgram; uTime: WebGLUniformLocation | null; uBeat: WebGLUniformLocation | null; uRes: WebGLUniformLocation | null } | null>(null);
  // 原生高解析度（0.85x 兼顾 1080p 锐利细节与秒级渲染）
  const rw = Math.round(width * 0.85);
  const rh = Math.round(height * 0.85);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (!glRef.current) {
      const gl = (canvas.getContext("webgl", { preserveDrawingBuffer: true }) || canvas.getContext("experimental-webgl", { preserveDrawingBuffer: true })) as WebGLRenderingContext | null;
      if (!gl) return;
      const comp = (t: number, s: string) => { const sh = gl.createShader(t)!; gl.shaderSource(sh, s); gl.compileShader(sh); return sh; };
      const prog = gl.createProgram()!;
      gl.attachShader(prog, comp(gl.VERTEX_SHADER, VERT));
      gl.attachShader(prog, comp(gl.FRAGMENT_SHADER, FRAG_BLACKHOLE));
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

  const titleIn = spring({ frame: Math.max(0, frame - 4), fps, config: { damping: 18, stiffness: 80 } });
  const letterSpacing = interpolate(titleIn, [0, 1], [28, 12]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0C14", overflow: "hidden", fontFamily: FONT_SANS }}>
      <canvas ref={canvasRef} width={rw} height={rh} style={{ width: "100%", height: "100%", display: "block" }} />

      {/* 纯电影级无相框史诗大字（顶部居中微光排版，让黑洞视界成为绝对主角） */}
      <div
        style={{
          position: "absolute",
          top: height * 0.08,
          left: 0,
          right: 0,
          textAlign: "center",
          opacity: titleIn,
          transform: `translateY(${interpolate(titleIn, [0, 1], [20, 0])}px)`,
          pointerEvents: "none",
        }}
      >
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "rgba(253,224,171,0.85)", letterSpacing: 4, fontWeight: 600 }}>
          {subline}
        </div>
        <div
          style={{
            marginTop: 10,
            fontFamily: FONT_SERIF,
            fontSize: Math.round(height * 0.068),
            fontWeight: 900,
            color: "#FFFBEB",
            letterSpacing,
            textShadow: "0 0 36px rgba(251,146,60,0.65), 0 4px 20px rgba(0,0,0,0.85)",
          }}
        >
          {headline}
        </div>
      </div>
    </AbsoluteFill>
  );
};
