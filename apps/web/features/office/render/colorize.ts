/**
 * Photoshop-style Colorize for the grayscale floor and wall art: each pixel's luminance, with
 * contrast and brightness applied, becomes a colour of the given hue and saturation.
 * Adapted from Pixel Agents (`webview-ui/src/office/colorize.ts`, MIT, © 2026 Pablo De Lucca —
 * see THIRD_PARTY_NOTICES.md), working on RGBA bytes instead of hex strings.
 */
export interface Hsbc {
  /** hue 0–360 */
  h: number;
  /** saturation 0–100 */
  s: number;
  /** brightness −100…100 */
  b: number;
  /** contrast −100…100 */
  c: number;
}

export function hslToRgb(h: number, s: number, l: number): [number, number, number] {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const hp = (((h % 360) + 360) % 360) / 60;
  const x = c * (1 - Math.abs((hp % 2) - 1));
  const [r1, g1, b1] =
    hp < 1 ? [c, x, 0] : hp < 2 ? [x, c, 0] : hp < 3 ? [0, c, x] : hp < 4 ? [0, x, c] : hp < 5 ? [x, 0, c] : [c, 0, x];
  const m = l - c / 2;
  const to = (v: number) => Math.max(0, Math.min(255, Math.round((v + m) * 255)));
  return [to(r1), to(g1), to(b1)];
}

/** Colorize RGBA pixels in place (transparent pixels stay as they are). */
export function colorizePixels(data: Uint8ClampedArray, color: Hsbc): void {
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] === 0) continue;
    let l = (0.299 * data[i]! + 0.587 * data[i + 1]! + 0.114 * data[i + 2]!) / 255;
    if (color.c !== 0) l = 0.5 + (l - 0.5) * ((100 + color.c) / 100);
    if (color.b !== 0) l += color.b / 200;
    l = Math.max(0, Math.min(1, l));
    const [r, g, b] = hslToRgb(color.h, color.s / 100, l);
    data[i] = r;
    data[i + 1] = g;
    data[i + 2] = b;
  }
}
