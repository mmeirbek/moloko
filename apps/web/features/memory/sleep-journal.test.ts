import type { SleepRunOut } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { runState, summaryParts, waiting } from "./sleep-journal";

const run = (over: Partial<SleepRunOut> = {}): SleepRunOut => ({
  id: "r",
  started_at: "2026-12-03T03:00:00Z",
  finished_at: "2026-12-03T03:01:00Z",
  calls: 2,
  cost_usd: "0",
  merged: 0,
  closed: 0,
  proposed: 0,
  stopped: null,
  error: null,
  items: [],
  ...over,
});

describe("sleep journal", () => {
  it("names only what the night did", () => {
    expect(summaryParts(run())).toEqual([]);
    expect(summaryParts(run({ merged: 3, proposed: 1 }))).toEqual([
      { key: "merged", n: 3 },
      { key: "proposed", n: 1 },
    ]);
  });

  it("never shows a failed or unfinished run as done", () => {
    expect(runState(run({ finished_at: null }))).toBe("running");
    expect(runState(run({ error: "interrupted", stopped: "max_calls" }))).toBe("error");
    expect(runState(run({ stopped: "max_usd" }))).toBe("stopped");
    expect(runState(run())).toBe("done");
  });

  it("counts proposals still waiting for the owner", () => {
    const item = { id: "1", kind: "observation", facts: [], blocks: [], can_undo: false };
    expect(waiting(run({ items: [{ ...item, status: "proposed" }, { ...item, id: "2", status: "accepted" }] }))).toBe(1);
  });
});
