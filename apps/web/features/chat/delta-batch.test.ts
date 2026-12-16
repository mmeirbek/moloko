import { describe, expect, it } from "vitest";

import { deltaBatch } from "./delta-batch";

function frames() {
  const queued = new Map<number, () => void>();
  let next = 1;
  return {
    schedule: (run: () => void) => {
      queued.set(next, run);
      return next++;
    },
    cancel: (handle: number) => void queued.delete(handle),
    tick() {
      const runs = [...queued.values()];
      queued.clear();
      for (const run of runs) run();
    },
    get waiting() {
      return queued.size;
    },
  };
}

describe("deltaBatch", () => {
  it("hands over all tokens of a frame at once, in order", () => {
    const f = frames();
    const applied: string[] = [];
    const batch = deltaBatch((t) => applied.push(t), f.schedule, f.cancel);
    batch.push("Hel");
    batch.push("lo");
    batch.push(" world");
    expect(applied).toEqual([]);
    f.tick();
    expect(applied).toEqual(["Hello world"]);
    batch.push("!");
    f.tick();
    expect(applied).toEqual(["Hello world", "!"]);
  });

  it("schedules nothing once the tokens are handed over", () => {
    const f = frames();
    const batch = deltaBatch(() => {}, f.schedule, f.cancel);
    batch.push("a");
    f.tick();
    expect(f.waiting).toBe(0);
  });

  it("drop forgets waiting tokens (the full text replaces them)", () => {
    const f = frames();
    const applied: string[] = [];
    const batch = deltaBatch((t) => applied.push(t), f.schedule, f.cancel);
    batch.push("stale");
    batch.drop();
    f.tick();
    expect(applied).toEqual([]);
    expect(f.waiting).toBe(0);
  });

  it("flush hands over at once (before another change to the answer)", () => {
    const f = frames();
    const applied: string[] = [];
    const batch = deltaBatch((t) => applied.push(t), f.schedule, f.cancel);
    batch.push("now");
    batch.flush();
    expect(applied).toEqual(["now"]);
    expect(f.waiting).toBe(0);
  });
});
