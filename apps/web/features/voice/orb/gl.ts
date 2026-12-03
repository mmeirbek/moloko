/*
 * The voice orb in WebGL 1 (issue #104): one full-canvas triangle and one fragment shader, no
 * library. A sphere whose inside is a slowly flowing, domain-warped cloud in three shades of the
 * emotion's colour, lit softly from the top left, with a thin bright rim and a faint halo.
 *
 * Kept cheap for a phone: two-octave gradient noise, four noise layers per pixel, the canvas at
 * most 2× the CSS size. Not unit-tested (it needs a GPU); stills from Playwright are in the PR.
 */

import type { Colors } from "./emotions";
import type { OrbParams } from "./motion";

const VERTEX = `
attribute vec2 a_pos;
void main() { gl_Position = vec4(a_pos, 0.0, 1.0); }
`;

const FRAGMENT = `
precision highp float;
uniform vec2 u_res;
uniform float u_time;
uniform float u_angle;
uniform float u_radius;
uniform float u_warp;
uniform float u_glow;
uniform float u_desat;
uniform float u_level;
uniform float u_dark;
uniform vec3 u_c0;
uniform vec3 u_c1;
uniform vec3 u_c2;

float hash(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

// Gradient noise: soft, round shapes without the cell-like blobs of value noise.
vec2 grad(vec2 i) {
  float a = 6.2831853 * hash(i);
  return vec2(cos(a), sin(a));
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  float a = dot(grad(i), f);
  float b = dot(grad(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
  float c = dot(grad(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
  float d = dot(grad(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
  return 0.5 + 0.75 * mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm(vec2 p) {
  float v = 0.5 * noise(p);
  p = mat2(1.6, 1.2, -1.2, 1.6) * p;
  v += 0.25 * noise(p);
  return v / 0.75;
}

void main() {
  float side = min(u_res.x, u_res.y);
  vec2 uv = (gl_FragCoord.xy - 0.5 * u_res) / (0.5 * side);
  float r = length(uv);
  vec2 q = uv / u_radius;
  float d = length(q);
  float px = 2.0 / (side * u_radius);
  float mask = 1.0 - smoothstep(1.0 - 1.5 * px, 1.0 + 0.5 * px, d);

  vec3 rgb = vec3(0.0);
  float alpha = 0.0;

  if (mask > 0.0) {
    float z = sqrt(max(0.0, 1.0 - d * d));
    // The inside bends toward the edge like the surface of a ball.
    vec2 sp = q / (0.75 + 0.25 * z);
    float ca = cos(u_angle);
    float sa = sin(u_angle);
    sp = mat2(ca, -sa, sa, ca) * sp * 0.8;
    float t = u_time;
    vec2 w = vec2(fbm(sp + vec2(0.0, t)), fbm(sp + vec2(5.2, 1.3) - vec2(t * 0.8, 0.0)));
    w = (w - 0.5) * 2.0 * u_warp;
    float n = fbm(sp + 1.2 * w + vec2(t * 0.3, -t * 0.2));
    float n2 = fbm(0.8 * sp - 1.2 * w.yx + vec2(7.0 - t * 0.25, t * 0.15));

    // Light at the top, the colour gathers toward the bottom; clouds drift through both.
    float low = clamp(0.5 - 0.5 * q.y + 0.12 * q.x, 0.0, 1.0);
    vec3 col = mix(u_c2, u_c1, smoothstep(-0.05, 0.6, low + 0.6 * (n - 0.5)));
    col = mix(col, u_c0, 0.6 * smoothstep(0.38, 0.85, n2) * (0.3 + 0.7 * low));
    col = mix(col, u_c2, 0.8 * smoothstep(0.42, 0.82, n) * (1.0 - 0.35 * low));

    // Very soft volume: a touch of light from the top left and a diffuse highlight.
    vec3 normal = vec3(q, z);
    float light = dot(normal, normalize(vec3(-0.45, 0.55, 0.7)));
    col *= 0.95 + 0.08 * light;
    // The rim: light on a dark page, the colour itself on a light one (the edge stays visible).
    float rim = pow(1.0 - z, 2.5);
    col = mix(col, mix(u_c1, u_c2, u_dark), 0.4 * rim);
    float spot = exp(-5.0 * dot(q - vec2(-0.35, 0.45), q - vec2(-0.35, 0.45)));
    col = mix(col, vec3(1.0), 0.16 * spot);
    // The voice lights it from the inside.
    col = mix(col, u_c2, 0.2 * u_level * z);

    float grey = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(col, vec3(grey), u_desat);
    rgb = col * mask;
    alpha = mask;
  }

  // The halo: the base colour fading out around the ball.
  float out_ = max(r - u_radius, 0.0);
  float halo = u_glow * mix(0.28, 0.42, u_dark) * exp(-out_ * 10.0) * (1.0 - smoothstep(0.82, 1.0, r));
  vec3 haloColor = mix(u_c1, vec3(dot(u_c1, vec3(0.299, 0.587, 0.114))), u_desat);
  rgb += haloColor * halo * (1.0 - mask);
  alpha += halo * (1.0 - mask);
  gl_FragColor = vec4(rgb, alpha);
}
`;

export type OrbFrame = OrbParams & {
  /** Accumulated flow (noise time) and turn (radians): speed changes never jump. */
  time: number;
  angle: number;
  level: number;
  dark: boolean;
  colors: Colors;
};

export type OrbRenderer = {
  draw(frame: OrbFrame): void;
  dispose(): void;
};

function compile(gl: WebGLRenderingContext, type: number, source: string): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    console.warn("voice orb: shader", gl.getShaderInfoLog(shader));
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

/** A WebGL orb on this canvas, or null when WebGL is not available (use the fallback). */
export function createGlOrb(canvas: HTMLCanvasElement): OrbRenderer | null {
  const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power" });
  if (!gl) return null;
  const vs = compile(gl, gl.VERTEX_SHADER, VERTEX);
  const fs = compile(gl, gl.FRAGMENT_SHADER, FRAGMENT);
  const program = gl.createProgram();
  if (!vs || !fs || !program) return null;
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    console.warn("voice orb: link", gl.getProgramInfoLog(program));
    return null;
  }
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const pos = gl.getAttribLocation(program, "a_pos");
  gl.enableVertexAttribArray(pos);
  gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);

  const names = ["u_res", "u_time", "u_angle", "u_radius", "u_warp", "u_glow", "u_desat", "u_level", "u_dark", "u_c0", "u_c1", "u_c2"] as const;
  const u = Object.fromEntries(names.map((n) => [n, gl.getUniformLocation(program, n)])) as Record<(typeof names)[number], WebGLUniformLocation | null>;

  return {
    draw(f) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(u.u_res, canvas.width, canvas.height);
      gl.uniform1f(u.u_time, f.time);
      gl.uniform1f(u.u_angle, f.angle);
      gl.uniform1f(u.u_radius, f.radius);
      gl.uniform1f(u.u_warp, f.warp);
      gl.uniform1f(u.u_glow, f.glow);
      gl.uniform1f(u.u_desat, f.desat);
      gl.uniform1f(u.u_level, f.level);
      gl.uniform1f(u.u_dark, f.dark ? 1 : 0);
      gl.uniform3fv(u.u_c0, f.colors[0]);
      gl.uniform3fv(u.u_c1, f.colors[1]);
      gl.uniform3fv(u.u_c2, f.colors[2]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    dispose() {
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
    },
  };
}
