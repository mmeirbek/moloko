/*
 * The voice orb's emotion colours (issue #104) — the one place the palette lives.
 *
 * The owner: «afraid → light blue, angry → red, happy → yellow, grey by default». Each emotion is
 * three shades (deep, base, light) so the inside of the orb is a living mix, never a flat fill.
 * The server strips the model's `[[emotion:…]]` tags and sends `message.emotion` events; this
 * file only turns their labels into colours.
 */

export const EMOTIONS = ["neutral", "joy", "fear", "anger", "sadness", "surprise", "care"] as const;
export type Emotion = (typeof EMOTIONS)[number];

/** [deep, base, light] as #rrggbb. */
export const PALETTE: Record<Emotion, readonly [string, string, string]> = {
  neutral: ["#6b7380", "#a8afba", "#f1f3f6"], // grey
  joy: ["#e8a200", "#ffd43b", "#fff7cf"], // yellow
  fear: ["#2f8fd8", "#8fd4ff", "#eaf8ff"], // light blue (голубой)
  anger: ["#a50f2a", "#ec3a3a", "#ffab94"], // red
  sadness: ["#43289a", "#8b6cf0", "#ddd2ff"], // violet
  surprise: ["#e0560b", "#ff9b3d", "#ffe3bf"], // orange
  care: ["#178253", "#4fd18b", "#d8f8e6"], // green
};

/** A label from the server (or anything else) → one of ours; unknown → neutral. */
export function normalizeEmotion(label: unknown): Emotion {
  return (EMOTIONS as readonly unknown[]).includes(label) ? (label as Emotion) : "neutral";
}

/** Where a feeling starts in the clean answer text (`at`, from the server). */
export type EmotionMark = { at: number; emotion: Emotion };

/** The feeling at `offset` of the answer: the last mark at or before it, else neutral. */
export function emotionAt(marks: readonly EmotionMark[], offset: number): Emotion {
  let found: Emotion = "neutral";
  for (const m of marks) if (m.at <= offset) found = m.emotion;
  return found;
}

export type Rgb = readonly [number, number, number];
/** Three colours, 0…1 per channel: [deep, base, light]. */
export type Colors = readonly [Rgb, Rgb, Rgb];

export function hexToRgb(hex: string): Rgb {
  const n = parseInt(hex.replace("#", ""), 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

export function colorsOf(emotion: Emotion): Colors {
  const [a, b, c] = PALETTE[emotion];
  return [hexToRgb(a), hexToRgb(b), hexToRgb(c)];
}

export function mixColors(a: Colors, b: Colors, t: number): Colors {
  const k = Math.min(1, Math.max(0, t));
  // In linear light (≈ squares): the middle of a fade stays bright instead of turning muddy.
  const lin = (u: number, v: number) => Math.sqrt(u * u + (v * v - u * u) * k);
  const mix = (x: Rgb, y: Rgb): Rgb => [lin(x[0], y[0]), lin(x[1], y[1]), lin(x[2], y[2])];
  return [mix(a[0], b[0]), mix(a[1], b[1]), mix(a[2], b[2])];
}

export const FADE_MS = 750;

/**
 * A colour change in progress. `to()` starts a new fade from wherever the colour is now, so
 * quick changes never jump.
 */
export class ColorFade {
  private from: Colors;
  private target: Colors;
  private start = -Infinity;

  constructor(
    emotion: Emotion,
    private readonly duration = FADE_MS,
  ) {
    this.from = this.target = colorsOf(emotion);
  }

  to(emotion: Emotion, now: number) {
    const next = colorsOf(emotion);
    if (next.every((c, i) => c.every((v, j) => v === this.target[i]![j]))) return;
    this.from = this.at(now);
    this.target = next;
    this.start = now;
  }

  /** The colours at `now` (ease in and out). */
  at(now: number): Colors {
    const t = Math.max(0, (now - this.start) / this.duration);
    if (t >= 1) return this.target;
    return mixColors(this.from, this.target, t * t * (3 - 2 * t));
  }

  /** Still changing at `now` (the reduced-motion picture redraws only then). */
  moving(now: number): boolean {
    return now - this.start < this.duration;
  }
}
