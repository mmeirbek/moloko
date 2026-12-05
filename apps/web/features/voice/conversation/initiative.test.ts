import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { mayInitiate, Nudges, type Quiet } from "./initiative";

const calm: Quiet = { phase: "listening", muted: false, typing: false, hidden: false };

function setup(settings = { nudgeSeconds: 8, nudgeMax: 2 }) {
  const quiet = { ...calm };
  const said: number[] = [];
  const nudges = new Nudges(
    () => settings,
    () => quiet,
    () => said.push(Date.now()),
  );
  return { quiet, said, nudges };
}

describe("moloko speaking first", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("only into a silence: not over the owner, typing, a mute, a call or a hidden tab", () => {
    expect(mayInitiate(calm)).toBe(true);
    for (const phase of ["hearing", "transcribing", "thinking", "speaking", "paused", "off"] as const) {
      expect(mayInitiate({ ...calm, phase })).toBe(false);
    }
    expect(mayInitiate({ ...calm, typing: true })).toBe(false);
    expect(mayInitiate({ ...calm, muted: true })).toBe(false);
    expect(mayInitiate({ ...calm, hidden: true })).toBe(false);
  });

  it("follows up after the silence, at most the limit in a row, then waits for the owner", () => {
    const { said, nudges } = setup();
    nudges.spoke();
    vi.advanceTimersByTime(7999);
    expect(said).toHaveLength(0);
    vi.advanceTimersByTime(1);
    expect(said).toHaveLength(1);
    nudges.spoke(); // the follow-up was spoken
    vi.advanceTimersByTime(8000);
    expect(said).toHaveLength(2);
    nudges.spoke();
    vi.advanceTimersByTime(60_000);
    expect(said).toHaveLength(2); // the limit: quiet until the owner speaks
    nudges.ownerActed();
    nudges.spoke(); // moloko answered the owner: follow-ups may come again
    vi.advanceTimersByTime(8000);
    expect(said).toHaveLength(3);
  });

  it("never fires while the owner talks or types, and waits again after", () => {
    const { quiet, said, nudges } = setup({ nudgeSeconds: 8, nudgeMax: 1 });
    nudges.spoke();
    vi.advanceTimersByTime(5000);
    quiet.typing = true;
    nudges.changed();
    vi.advanceTimersByTime(20_000);
    expect(said).toHaveLength(0);
    quiet.typing = false; // the field was cleared without sending
    nudges.changed();
    vi.advanceTimersByTime(8000);
    expect(said).toHaveLength(1);

    nudges.ownerActed();
    nudges.spoke();
    quiet.phase = "hearing"; // the owner started speaking just as the timer ran out
    vi.advanceTimersByTime(8000);
    expect(said).toHaveLength(1);
  });

  it("is off with zero seconds, and a speaking owner cancels the wait", () => {
    const off = setup({ nudgeSeconds: 0, nudgeMax: 2 });
    off.nudges.spoke();
    vi.advanceTimersByTime(60_000);
    expect(off.said).toHaveLength(0);

    const { said, nudges } = setup();
    nudges.spoke();
    vi.advanceTimersByTime(4000);
    nudges.ownerActed();
    vi.advanceTimersByTime(60_000);
    expect(said).toHaveLength(0);
  });
});
