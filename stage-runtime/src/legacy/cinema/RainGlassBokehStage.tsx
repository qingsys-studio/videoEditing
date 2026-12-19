/**
 * 殿堂级电影造景 2：《Heartfelt》雨夜玻璃水滴折射 + 城市暖光散景（RainGlassBokehStage）
 * - 原生高解析度 GLSL 多层雨滴 SDF（静态微珠 + 缓滑大水滴 + 蜿蜒水痕）+ 真实法线镜头折射；
 * - 窗外虚化城市霓虹暖金/琥珀/冷蓝圆形光斑散景（Bokeh）+ 雨滴高光反射；
 * - 打破相框感：无边框柔光氛围构图，如王家卫/银翼杀手雨夜电影镜头！
 */

import React, { useEffect, useRef } from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { computeBeatPulse } from "../paradigms/layoutVariants.js";
import { extractScreenshotUrls, FONT_MONO, FONT_SANS, FONT_SERIF, type ParadigmSceneProps } from "../paradigms/types.js";

const VERT = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() { v_uv = a_pos * 0.5 + 0.5; gl_Position = vec4(a_pos, 0.0, 1.0); }
`;

const FRAG_RAIN = `
precision highp float;
varying vec2 v_uv;
uniform float u_time;
uniform float u_beat;
uniform vec2 u_res;

vec3 N13(float p) {
  vec3 p3 = fract(vec3(p) * vec3(0.1031, 0.11369, 0.13787));
  p3 += dot(p3, p3.yzx + 19.19);
  return fract(vec3((p3.x + p3.y) * p3.z, (p3.x + p3.z) * p3.y, (p3.y + p3.z) * p3.x));
}
float Saw(float b, float t) {
  return smoothstep(0.0, b, t) * smoothstep(1.0, b, t);
}

// BigWings Heartfelt 多层滑落雨滴 + 水痕计算
vec2 DropLayer(vec2 uv, float t) {
  vec2 UV = uv;
  uv.y += t * 0.72;
  vec2 a = vec2(6.0, 1.0);
  vec2 grid = a * 2.0;
  vec2 id = floor(uv * grid);
  float colShift = fract(sin(id.x * 127.1) * 43758.5453);
  uv.y += colShift;
  id = floor(uv * grid);
  vec3 n = N13(id.x * 35.2 + id.y * 2376.1);
  vec2 st = fract(uv * grid) - vec2(0.5, 0.0);

  float x = n.x - 0.5;
  float y = UV.y * 20.0;
  float wiggle = sin(y + sin(y));
  x += wiggle * (0.5 - abs(x)) * (n.z - 0.5);
  x *= 0.7;
  float ti = fract(t + n.z);
  y = (Saw(0.85, ti) - 0.5) * 0.9 + 0.5;
  vec2 p = vec2(x, y);

  float d = length((st - p) * a.yx);
  float mainDrop = smoothstep(0.42, 0.0, d);

  float r = sqrt(smoothstep(1.0, y, st.y));
  float cd = abs(st.x - x);
  float trail = smoothstep(0.23 * r, 0.15 * r * r, cd);
  float trailFront = smoothstep(-0.02, 0.02, st.y - y);
  trail *= trailFront * r * r;

  float y2 = fract(UV.y * 10.0) + (st.y - 0.5);
  float dd = length(st - vec2(x, y2));
  float droplets = smoothstep(0.3, 0.0, dd) * r * trailFront;

  float m = mainDrop + droplets * r * trailFront;
  return vec2(m, trail);
}

float StaticDrops(vec2 uv, float t) {
  uv *= 38.0;
  vec2 id = floor(uv);
  uv = fract(uv) - 0.5;
  vec3 n = N13(id.x * 107.45 + id.y * 3543.654);
  vec2 p = (n.xy - 0.5) * 0.7;
  float d = length(uv - p);
  float fade = Saw(0.025, fract(t + n.z));
  return smoothstep(0.32, 0.0, d) * fract(n.z * 10.0) * fade;
}

// 窗外雨夜城市霓虹散景（暖琥珀 + 青蓝 + 樱红电影感 Bokeh）
vec3 cityBokeh(vec2 uv, float blur) {
  vec3 bg = mix(vec3(0.05, 0.08, 0.16), vec3(0.14, 0.10, 0.18), smoothstep(0.0, 1.0, uv.y));
  // 18 颗虚化城市路灯与霓虹大光斑
  for (int i = 0; i < 18; i++) {
    float fi = float(i);
    vec3 h = N13(fi * 17.3 + 4.1);
    vec2 pos = vec2(h.x * 1.8 - 0.9, h.y * 0.95 - 0.45);
    pos.x += sin(u_time * 0.15 + fi) * 0.02;
    float rad = (0.045 + h.z * 0.085) * (0.85 + blur * 0.65);
    float d = length(uv - pos);
    float disc = smoothstep(rad, rad * 0.35, d);
    float ring = smoothstep(rad, rad * 0.82, d) * smoothstep(rad * 0.65, rad * 0.85, d) * 0.35;
    vec3 lightCol = i < 6 ? vec3(1.0, 0.68, 0.28) : (i < 12 ? vec3(0.22, 0.78, 1.0) : vec3(1.0, 0.30, 0.52));
    bg += lightCol * (disc * 0.38 + ring) * (0.75 + u_beat * 0.25);
  }
  return bg;
}

void main() {
  vec2 uv = (v_uv - 0.5) * vec2(u_res.x / max(1.0, u_res.y), 1.0);
  float t = u_time * 0.22;

  float sDrops = StaticDrops(uv, t) * 0.85;
  vec2 l1 = DropLayer(uv * 1.15, t);
  vec2 l2 = DropLayer(uv * 1.85 + 3.4, t * 1.15);
  float c = smoothstep(0.26, 1.0, sDrops + l1.x + l2.x);
  float trail = max(l1.y, l2.y);

  // 通过有限差分计算水滴凸透镜表面法线
  vec2 e = vec2(0.0025, 0.0);
  float cx = smoothstep(0.26, 1.0, StaticDrops(uv + e, t) * 0.85 + DropLayer((uv + e) * 1.15, t).x + DropLayer((uv + e) * 1.85 + 3.4, t * 1.15).x);
  float cy = smoothstep(0.26, 1.0, StaticDrops(uv + e.yx, t) * 0.85 + DropLayer((uv + e.yx) * 1.15, t).x + DropLayer((uv + e.yx) * 1.85 + 3.4, t * 1.15).x);
  vec2 normal = vec2(cx - c, cy - c);

  // 水滴折射偏移 + 高光边缘反光
  vec2 refractedUv = uv + normal * 0.55;
  float blurAmt = clamp(1.0 - max(c, trail * 0.85), 0.15, 1.0);
  vec3 col = cityBokeh(refractedUv, blurAmt);

  // 水珠顶部高光点
  float spec = pow(clamp(dot(normalize(vec3(normal * 8.0, 1.0)), normalize(vec3(0.4, 0.7, 0.6))), 0.0, 1.0), 16.0);
  col += vec3(0.95, 0.98, 1.0) * spec * c * 0.65;
  col = mix(col, col * vec3(0.88, 0.95, 1.08), 0.22);

  gl_FragColor = vec4(clamp(col, 0.068, 1.0), 1.0);
}
`;

export const RainGlassBokehStage: React.FC<ParadigmSceneProps> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const props = spec.motion_spec?.props || {};
  const headline = String(props.headline || "雨夜微光 · 电影氛围");
  const subline = String(props.subline || "RAIN ON GLASS REFRACTION · CINEMATIC BOKEH");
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
      gl.attachShader(prog, comp(gl.FRAGMENT_SHADER, FRAG_RAIN));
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

  const enter = spring({ frame, fps, config: { damping: 18, stiffness: 85 } });
  const showCard = Boolean(props.show_media && urls[0]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B1020", overflow: "hidden", fontFamily: FONT_SANS }}>
      <canvas ref={canvasRef} width={rw} height={rh} style={{ width: "100%", height: "100%", display: "block" }} />

      {/* 无相框电影感视觉排版（可选极简柔光玻璃窗，默认全屏沉浸雨夜大片） */}
      <div
        style={{
          position: "absolute",
          left: width * 0.08,
          right: width * 0.08,
          top: showCard ? height * 0.1 : height * 0.28,
          textAlign: showCard ? "left" : "center",
          opacity: enter,
          transform: `translateY(${interpolate(enter, [0, 1], [24, 0])}px)`,
          zIndex: 5,
        }}
      >
        <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "rgba(253,186,116,0.9)", letterSpacing: 3.5, fontWeight: 700 }}>
          {subline}
        </div>
        <div
          style={{
            marginTop: 12,
            fontFamily: FONT_SERIF,
            fontSize: Math.round(height * (showCard ? 0.056 : 0.078)),
            fontWeight: 900,
            color: "#FFF7ED",
            letterSpacing: 6,
            textShadow: "0 6px 32px rgba(0,0,0,0.85), 0 0 28px rgba(251,146,60,0.4)",
          }}
        >
          {headline}
        </div>
      </div>

      {showCard ? (
        <div
          style={{
            position: "absolute",
            right: width * 0.07,
            top: height * 0.24,
            width: width * 0.52,
            height: height * 0.5,
            borderRadius: 16,
            overflow: "hidden",
            boxShadow: "0 30px 80px rgba(0,0,0,0.7)",
            border: "1px solid rgba(255,255,255,0.22)",
            opacity: enter,
            zIndex: 4,
          }}
        >
          <img src={urls[0]} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
