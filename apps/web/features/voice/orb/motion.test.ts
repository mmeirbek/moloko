import { describe, expect, it } from "vitest";

import { approach, easeParams, modeOf, orbTargets, smoothLevel } from "./motion";

describe("orb motion", () => {
  it("maps the conversation's phase to a mode", () => {
    expect(modeOf("off")).toBe("idle");
    expect(modeOf("listening")).toBe("listening");
    expect(modeOf("hearing")).toBe("listening");
    expect(modeOf("transcribing")).toBe("thinking");
    expect(modeOf("thinking")).toBe("thinking");
    expect(modeOf("speaking")).toBe("speaking");
    expect(modeOf("paused")).toBe("paused");
  });

  it("idle breathes slowly and gently", () => {
    const sizes = Array.from({ length: 60 }, (_, i) => orbTargets("idle", 0, i / 10).radius);
    const swing = Math.max(...sizes) - Math.min(...sizes);
    expect(swing).toBeGreaterThan(0.01);
    expect(swing).toBeLessThan(0.04);
  });

  it("a voice swells it while listening or speaking, not while thinking", () => {
    for (const mode of ["listening", "speaking"] as const) {
      expect(orbTargets(mode, 1, 0).radius).toBeGreaterThan(orbTargets(mode, 0, 0).radius + 0.07);
      expect(orbTargets(mode, 1, 0).glow).toBeGreaterThan(orbTargets(mode, 0, 0).glow);
    }
    expect(orbTargets("thinking", 1, 0)).toEqual(orbTargets("thinking", 0, 0));
  });

  it("thinking swirls faster than idle; paused is still and grey", () => {
    expect(orbTargets("thinking", 0, 0).swirl).toBeGreaterThan(3 * orbTargets("idle", 0, 0).swirl);
    expect(orbTargets("thinking", 0, 0).flow).toBeGreaterThan(orbTargets("idle", 0, 0).flow);
    expect(orbTargets("paused", 0, 0).flow).toBeLessThan(orbTargets("idle", 0, 0).flow);
    expect(orbTargets("paused", 0, 0).desat).toBeGreaterThan(0.5);
    expect(orbTargets("idle", 0, 0).desat).toBe(0);
  });

  it("never grows past the canvas (room for the halo)", () => {
    for (const mode of ["idle", "listening", "thinking", "speaking", "paused"] as const)
      for (let t = 0; t < 10; t += 0.37) expect(orbTargets(mode, 5, t).radius).toBeLessThan(0.82);
  });

  it("eases toward the target the same at any frame rate", () => {
    const at60 = Array.from({ length: 60 }).reduce<number>((v) => approach(v, 1, 1 / 60, 3), 0);
    const at30 = Array.from({ length: 30 }).reduce<number>((v) => approach(v, 1, 1 / 30, 3), 0);
    expect(at60).toBeCloseTo(at30, 6);
    const from = orbTargets("idle", 0, 0);
    const to = orbTargets("speaking", 1, 0);
    const next = easeParams(from, to, 1 / 60);
    expect(next.radius).toBeGreaterThan(from.radius);
    expect(next.radius).toBeLessThan(to.radius);
    // size follows the voice faster than the colour of motion changes
    expect((next.radius - from.radius) / (to.radius - from.radius)).toBeGreaterThan((next.flow - from.flow) / (to.flow - from.flow));
  });

  it("the level rises fast and falls softly", () => {
    const up = smoothLevel(0, 1, 0.05);
    const down = 1 - smoothLevel(1, 0, 0.05);
    expect(up).toBeGreaterThan(down * 2);
    expect(smoothLevel(0, 7, 10)).toBeCloseTo(1);
  });
});
