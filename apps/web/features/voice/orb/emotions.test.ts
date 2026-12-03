import { describe, expect, it } from "vitest";

import { SentenceSplitter } from "../conversation/sentences";
import { feedFelt } from "./emotion-sentences";
import { ColorFade, colorsOf, emotionAt, EMOTIONS, FADE_MS, hexToRgb, mixColors, normalizeEmotion, PALETTE } from "./emotions";

const hue = (hex: string) => {
  const [r, g, b] = hexToRgb(hex);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  if (max === min) return null; // grey
  const d = max - min;
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
};

describe("emotion colours", () => {
  it("every emotion has three shades, from deep to light", () => {
    for (const e of EMOTIONS) {
      const [deep, base, light] = colorsOf(e).map((c) => c[0] * 0.299 + c[1] * 0.587 + c[2] * 0.114);
      expect(deep).toBeLessThan(base!);
      expect(base).toBeLessThan(light!);
    }
  });

  it("matches what the owner asked for", () => {
    const sat = (hex: string) => {
      const c = hexToRgb(hex);
      return Math.max(...c) - Math.min(...c);
    };
    expect(sat(PALETTE.neutral[1])).toBeLessThan(0.1); // grey by default
    const base = (e: keyof typeof PALETTE) => hue(PALETTE[e][1])!;
    expect(base("joy")).toBeGreaterThan(40); // yellow
    expect(base("joy")).toBeLessThan(60);
    expect(base("fear")).toBeGreaterThan(190); // light blue
    expect(base("fear")).toBeLessThan(215);
    expect(hexToRgb(PALETTE.fear[1])[2]).toBeGreaterThan(0.9); // light
    expect(base("anger") < 10 || base("anger") > 350).toBe(true); // red
    expect(base("sadness")).toBeGreaterThan(245); // violet
    expect(base("sadness")).toBeLessThan(285);
    expect(base("surprise")).toBeGreaterThan(20); // orange
    expect(base("surprise")).toBeLessThan(40);
    expect(base("care")).toBeGreaterThan(120); // green
    expect(base("care")).toBeLessThan(160);
  });

  it("unknown labels are neutral", () => {
    expect(normalizeEmotion("joy")).toBe("joy");
    expect(normalizeEmotion("rage")).toBe("neutral");
    expect(normalizeEmotion(undefined)).toBe("neutral");
  });

  it("the feeling at an offset is the last mark before it", () => {
    const marks = [
      { at: 0, emotion: "joy" as const },
      { at: 12, emotion: "sadness" as const },
    ];
    expect(emotionAt([], 5)).toBe("neutral");
    expect(emotionAt(marks, 0)).toBe("joy");
    expect(emotionAt(marks, 11)).toBe("joy");
    expect(emotionAt(marks, 12)).toBe("sadness");
  });

  it("cross-fades smoothly and restarts from where it is", () => {
    const fade = new ColorFade("neutral");
    expect(fade.at(0)).toEqual(colorsOf("neutral"));
    fade.to("anger", 1000);
    expect(fade.moving(1000 + FADE_MS / 2)).toBe(true);
    expect(fade.at(1000)).toEqual(colorsOf("neutral"));
    expect(fade.at(1000 + FADE_MS / 2)).toEqual(mixColors(colorsOf("neutral"), colorsOf("anger"), 0.5));
    expect(fade.at(1000 + FADE_MS)).toEqual(colorsOf("anger"));
    expect(fade.moving(1000 + FADE_MS)).toBe(false);
    // Halfway, a new feeling: it starts from the half-mixed colour, no jump.
    const fade2 = new ColorFade("neutral");
    fade2.to("joy", 0);
    const mid = fade2.at(FADE_MS / 2);
    fade2.to("fear", FADE_MS / 2);
    expect(fade2.at(FADE_MS / 2)).toEqual(mid);
    // The same feeling again changes nothing.
    fade2.to("fear", FADE_MS);
    expect(fade2.at(FADE_MS * 2)).toEqual(colorsOf("fear"));
  });
});

describe("feelings of spoken sentences", () => {
  const speak = (text: string, chunks: number[], marks: { at: number; emotion: "joy" | "sadness" | "anger" }[]) => {
    const splitter = new SentenceSplitter();
    const out = [];
    let fed = 0;
    for (const end of chunks) {
      out.push(...feedFelt(splitter, text.slice(0, end), fed, marks));
      fed = end;
    }
    out.push(...feedFelt(splitter, text, fed, marks, true));
    return out.map((s) => `${s.emotion}: ${s.text}`);
  };
  const text = "Great news, you got it! But she left. Sorry.";
  const marks = [
    { at: 0, emotion: "joy" as const },
    { at: text.indexOf("But"), emotion: "sadness" as const },
  ];

  it("each sentence keeps the feeling it began with", () => {
    expect(speak(text, [], marks)).toEqual(["joy: Great news, you got it!", "sadness: But she left.", "sadness: Sorry."]);
  });

  it("however the text was chunked", () => {
    const want = ["joy: Great news, you got it!", "sadness: But she left.", "sadness: Sorry."];
    expect(speak(text, [24, 25, 30], marks)).toEqual(want);
    expect(speak(text, [5, 23, 26, 40], marks)).toEqual(want);
    expect(speak(text, Array.from({ length: text.length }, (_, i) => i + 1), marks)).toEqual(want);
  });

  it("no marks: neutral", () => {
    expect(speak("Hello there. Bye.", [3], [])).toEqual(["neutral: Hello there.", "neutral: Bye."]);
  });
});
