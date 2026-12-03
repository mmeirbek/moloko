/*
 * The voice orb without WebGL, or with «reduce motion» on (issue #104): the same ball and
 * colours drawn with Canvas2D gradients — a lit sphere and two soft clouds that drift slowly
 * (still when motion is reduced).
 */

import type { Rgb } from "./emotions";
import type { OrbFrame, OrbRenderer } from "./gl";

const css = (c: Rgb, a = 1) => `rgba(${Math.round(c[0] * 255)},${Math.round(c[1] * 255)},${Math.round(c[2] * 255)},${a})`;

function desaturate(c: Rgb, k: number): Rgb {
  const g = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2];
  return [c[0] + (g - c[0]) * k, c[1] + (g - c[1]) * k, c[2] + (g - c[2]) * k];
}

export function createCanvasOrb(canvas: HTMLCanvasElement): OrbRenderer | null {
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  return {
    draw(f: OrbFrame) {
      const { width: w, height: h } = canvas;
      const half = Math.min(w, h) / 2;
      const cx = w / 2;
      const cy = h / 2;
      const r = f.radius * half;
      const [deep, base, light] = f.colors.map((c) => desaturate(c, f.desat)) as [Rgb, Rgb, Rgb];
      ctx.clearRect(0, 0, w, h);

      const halo = ctx.createRadialGradient(cx, cy, r * 0.9, cx, cy, half);
      halo.addColorStop(0, css(base, f.glow * (f.dark ? 0.42 : 0.28)));
      halo.addColorStop(1, css(base, 0));
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, w, h);

      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.clip();
      // Like the shader: light at the top, the colour gathering toward the bottom.
      const body = ctx.createLinearGradient(cx - r * 0.2, cy - r, cx + r * 0.2, cy + r);
      body.addColorStop(0, css(light));
      body.addColorStop(0.6, css(base));
      body.addColorStop(1, css(base));
      ctx.fillStyle = body;
      ctx.fillRect(cx - r, cy - r, 2 * r, 2 * r);
      const depth = ctx.createRadialGradient(cx + r * 0.3, cy + r * 0.6, 0, cx + r * 0.3, cy + r * 0.6, r * 1.1);
      depth.addColorStop(0, css(deep, 0.45));
      depth.addColorStop(1, css(deep, 0));
      ctx.fillStyle = depth;
      ctx.fillRect(cx - r, cy - r, 2 * r, 2 * r);
      // Two soft clouds drifting around the inside.
      for (const [k, phase] of [
        [0.55, 0],
        [0.4, 2.4],
      ] as const) {
        const a = f.angle * 3 + f.time * 2 + phase;
        const x = cx + Math.cos(a) * r * 0.35;
        const y = cy + Math.sin(a * 0.8) * r * 0.3;
        const cloud = ctx.createRadialGradient(x, y, 0, x, y, r * k);
        cloud.addColorStop(0, css(light, 0.55));
        cloud.addColorStop(1, css(light, 0));
        ctx.fillStyle = cloud;
        ctx.fillRect(cx - r, cy - r, 2 * r, 2 * r);
      }
      ctx.restore();
    },
    dispose() {},
  };
}
