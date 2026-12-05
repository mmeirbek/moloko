import { describe, expect, it } from "vitest";

import { EnergyVad, rms } from "./vad";
import { concat, downsample, encodeWav } from "./wav";

const FRAME = 40; // ms

/** Feed `ms` of frames at `level`; collect the events. */
function feed(vad: EnergyVad, level: number, ms: number, guarded = false): string[] {
  const events: string[] = [];
  for (let t = 0; t < ms; t += FRAME) {
    const e = vad.process(level, FRAME, guarded);
    if (e) events.push(e);
  }
  return events;
}

describe("energy voice detector", () => {
  it("reports a short pause, speech after it, and can end the phrase at the pause", () => {
    const vad = new EnergyVad({ silenceMs: 700, pauseMs: 300 });
    feed(vad, 0.002, 1000);
    expect(feed(vad, 0.08, 800)).toEqual(["speechStart"]);
    expect(feed(vad, 0.002, 320)).toEqual(["pause"]);
    expect(vad.quietMs).toBeGreaterThanOrEqual(300);
    expect(feed(vad, 0.08, 200)).toEqual(["resume"]); // the owner went on
    expect(feed(vad, 0.002, 320)).toEqual(["pause"]);
    expect(vad.endNow()).toBe("speechEnd"); // the phrase sounded finished
    expect(vad.inSpeech).toBe(false);
    expect(vad.endNow()).toBeNull();
    expect(feed(vad, 0.002, 800)).toEqual([]); // nothing left to end
  });

  it("without a pause setting ends only after the full silence", () => {
    const vad = new EnergyVad({ silenceMs: 700 });
    feed(vad, 0.002, 1000);
    feed(vad, 0.08, 800);
    expect(feed(vad, 0.002, 720)).toEqual(["speechEnd"]);
  });

  it("hears a phrase and ends it after the silence setting", () => {
    const vad = new EnergyVad({ silenceMs: 700 });
    expect(feed(vad, 0.002, 1000)).toEqual([]); // a quiet room
    expect(feed(vad, 0.08, 1200)).toEqual(["speechStart"]);
    expect(feed(vad, 0.002, 600)).toEqual([]); // a pause between words is not the end
    expect(feed(vad, 0.08, 400)).toEqual([]);
    expect(feed(vad, 0.002, 720)).toEqual(["speechEnd"]);
  });

  it("ignores clicks shorter than the onset and reports a short burst as a misfire", () => {
    const vad = new EnergyVad({ silenceMs: 700 });
    feed(vad, 0.002, 1000);
    expect(feed(vad, 0.2, 80)).toEqual([]);
    expect(feed(vad, 0.002, 800)).toEqual([]);
    expect(feed(vad, 0.2, 200)).toEqual(["speechStart"]);
    expect(feed(vad, 0.002, 720)).toEqual(["misfire"]);
  });

  it("adapts to a noisy room", () => {
    const vad = new EnergyVad({ silenceMs: 700 });
    // A fan switched on: at first it sounds like speech, but it has no gaps, so within a few
    // seconds it becomes the floor and the "utterance" ends (Whisper hears nothing in it).
    expect(feed(vad, 0.03, 4000)).toEqual(["speechStart", "speechEnd"]);
    expect(feed(vad, 0.035, 3000)).toEqual([]); // from now on it is the room
    expect(feed(vad, 0.2, 400)).toEqual(["speechStart"]); // a voice well above it is heard
  });

  it("needs a louder, longer voice to interrupt while moloko speaks", () => {
    const vad = new EnergyVad({ silenceMs: 700 });
    feed(vad, 0.002, 1000);
    expect(feed(vad, 0.02, 1000, true)).toEqual([]); // its own voice leaking through
    expect(feed(vad, 0.2, 200, true)).toEqual([]); // not yet: guarded onset is longer
    expect(feed(vad, 0.2, 80, true)).toEqual(["speechStart"]);
  });

  it("computes levels and writes a 16 kHz WAV", async () => {
    expect(rms(new Float32Array([0.5, -0.5]))).toBeCloseTo(0.5);
    const second = new Float32Array(48_000).fill(0.25);
    const low = downsample(second, 48_000);
    expect(low.length).toBe(16_000);
    expect(low[100]).toBeCloseTo(0.25);
    const wav = encodeWav(concat([low.subarray(0, 8000), low.subarray(8000)]));
    expect(wav.size).toBe(44 + 32_000);
    const head = new DataView(await wav.arrayBuffer());
    expect(head.getUint32(24, true)).toBe(16_000);
  });
});
