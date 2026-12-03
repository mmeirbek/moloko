import { describe, expect, it } from "vitest";

import { SpeechQueue, type Clip } from "./speech-queue";

/** A promise with its resolve outside. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

const tick = () => new Promise((r) => setTimeout(r, 0));

/** A fake voice: synthesis and playback finish only when the test says so. */
function fakeVoice() {
  const log: string[] = [];
  const synth = new Map<string, { done: (clip: Clip | null) => void; signal: AbortSignal }>();
  const plays = new Map<string, () => void>();
  const synthesize = (text: string, signal: AbortSignal) => {
    log.push(`synth ${text}`);
    const d = deferred<Clip | null>();
    synth.set(text, { done: d.resolve, signal });
    return d.promise;
  };
  const clip = (text: string): Clip => {
    const ended = deferred<void>();
    return {
      play: () => {
        log.push(`play ${text}`);
        plays.set(text, () => ended.resolve());
        return ended.promise;
      },
      stop: () => {
        log.push(`stop ${text}`);
        ended.resolve();
      },
    };
  };
  return { log, synth, plays, synthesize, clip };
}

describe("speech queue", () => {
  it("plays in order, synthesising ahead while one plays, and reports first audio and drained", async () => {
    const v = fakeVoice();
    const events: string[] = [];
    const queue = new SpeechQueue(v.synthesize, { onFirstAudio: () => events.push("first"), onDrained: () => events.push("drained") });
    queue.push("A");
    queue.push("B");
    queue.push("C");
    expect(v.log).toEqual(["synth A", "synth B"]); // lookahead of two
    v.synth.get("B")!.done(v.clip("B")); // B is ready first, but A goes first
    await tick();
    expect(v.log).not.toContain("play B");
    v.synth.get("A")!.done(v.clip("A"));
    await tick();
    expect(v.log).toContain("play A");
    expect(v.log).toContain("synth C");
    expect(events).toEqual(["first"]);
    queue.end();
    v.plays.get("A")!();
    await tick();
    expect(v.log.at(-1)).toBe("play B");
    v.synth.get("C")!.done(v.clip("C"));
    v.plays.get("B")!();
    await tick();
    v.plays.get("C")!();
    await tick();
    expect(v.log.filter((l) => l.startsWith("play"))).toEqual(["play A", "play B", "play C"]);
    expect(events).toEqual(["first", "drained"]);
    expect(queue.busy).toBe(false);
  });

  it("cancel stops the sound, aborts synthesis and drops what was queued", async () => {
    const v = fakeVoice();
    const events: string[] = [];
    const queue = new SpeechQueue(v.synthesize, { onDrained: () => events.push("drained") });
    queue.push("A");
    queue.push("B");
    queue.push("C");
    v.synth.get("A")!.done(v.clip("A"));
    await tick();
    queue.end();
    queue.cancel();
    expect(v.log).toContain("stop A");
    expect(v.synth.get("B")!.signal.aborted).toBe(true);
    // A late result of the old answer is stopped, never played.
    v.synth.get("B")!.done(v.clip("B"));
    await tick();
    expect(v.log).not.toContain("play B");
    expect(v.synth.get("C")!.signal.aborted).toBe(true); // synthesised ahead while A played
    expect(queue.busy).toBe(false);
    expect(events).toEqual([]); // a cancelled answer is not "done"
    // The queue works again for the next answer.
    queue.push("D");
    v.synth.get("D")!.done(v.clip("D"));
    await tick();
    expect(v.log.at(-1)).toBe("play D");
  });

  it("tells when each sentence starts to sound, not when it was queued (the orb's colour)", async () => {
    const v = fakeVoice();
    const started: string[] = [];
    const queue = new SpeechQueue(v.synthesize);
    queue.push("A", () => started.push("A"));
    queue.push("B", () => started.push("B"));
    v.synth.get("A")!.done(v.clip("A"));
    v.synth.get("B")!.done(v.clip("B"));
    await tick();
    expect(started).toEqual(["A"]);
    v.plays.get("A")!();
    await tick();
    expect(started).toEqual(["A", "B"]);
  });

  it("skips a sentence that could not be synthesised", async () => {
    const v = fakeVoice();
    const events: string[] = [];
    const queue = new SpeechQueue(v.synthesize, { onDrained: () => events.push("drained") });
    queue.push("A");
    queue.push("B");
    queue.end();
    v.synth.get("A")!.done(null);
    v.synth.get("B")!.done(v.clip("B"));
    await tick();
    expect(v.log.filter((l) => l.startsWith("play"))).toEqual(["play B"]);
    v.plays.get("B")!();
    await tick();
    expect(events).toEqual(["drained"]);
  });
});
