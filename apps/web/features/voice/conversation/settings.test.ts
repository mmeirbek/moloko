import { afterEach, describe, expect, it, vi } from "vitest";

import { defaultVoiceMode, loadVoiceMode } from "./settings";

function stored(value: unknown) {
  vi.stubGlobal("window", { localStorage: { getItem: () => JSON.stringify(value) } });
}

describe("voice mode settings", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("starts fast and talkative: the fastest model, smart end, a greeting, one follow-up after 8 s", () => {
    stored({});
    const s = loadVoiceMode();
    expect(s).toEqual(defaultVoiceMode);
    expect([s.model, s.smartEnd, s.greet, s.nudgeSeconds, s.nudgeMax, s.filler]).toEqual(["auto", true, true, 8, 1, false]);
  });

  it("keeps follow-ups off at 0 and clamps the rest to what the settings offer", () => {
    stored({ nudgeSeconds: 0, nudgeMax: 9, silenceMs: 50 });
    expect(loadVoiceMode()).toMatchObject({ nudgeSeconds: 0, nudgeMax: 2, silenceMs: 500 });
    stored({ nudgeSeconds: 1, nudgeMax: 0, model: "" });
    expect(loadVoiceMode()).toMatchObject({ nudgeSeconds: 4, nudgeMax: 1, model: "auto" });
  });
});
