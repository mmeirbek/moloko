import { describe, expect, it } from "vitest";

import { turnSeconds } from "./step-items";

describe("turnSeconds", () => {
  it("is the time between start and finish, to a tenth of a second", () => {
    expect(turnSeconds({ started_at: "2026-12-03T10:00:00Z", finished_at: "2026-12-03T10:00:02.345Z" })).toBe(2.3);
  });
  it("is unknown while the turn runs or when a time is missing", () => {
    expect(turnSeconds({ started_at: "2026-12-03T10:00:00Z", finished_at: null })).toBeNull();
    expect(turnSeconds({ started_at: null, finished_at: "2026-12-03T10:00:00Z" })).toBeNull();
  });
});

describe("buildItems", () => {
  const ev = (id: string, type: string, payload: Record<string, unknown>, ts: string) =>
    ({ id, type, payload, timestamp: ts, seq: 0 }) as never;
  const call = (id: string, step: number, at: string) =>
    ({ id, step, tool_name: "terminal_run", args: { command: "pytest" }, status: "succeeded", is_error: false, result: "ok", created_at: at, started_at: at }) as never;
  const turn = (id: string, ordinal: number, step: number | null, start: string, status = "completed") =>
    ({ id, ordinal, step, status, started_at: start, finished_at: start, input: [], items: [], tool_calls: [], usage: {}, output: "" }) as never;

  it("puts each model turn before the step it decided, and leaves out the one still running", async () => {
    const { buildItems } = await import("./step-items");
    const items = buildItems({
      events: [
        ev("e1", "agent.message", { step: 1, text: "Смотрю тесты" }, "2026-12-04T10:00:01Z"),
        ev("e2", "agent.message", { step: 2, text: "Чиню" }, "2026-12-04T10:00:05Z"),
      ],
      calls: [call("c1", 1, "2026-12-04T10:00:02Z")],
      turns: [turn("t1", 1, 1, "2026-12-04T10:00:00Z"), turn("t2", 2, 2, "2026-12-04T10:00:04Z"), turn("t3", 3, 3, "2026-12-04T10:00:09Z", "running")],
    });
    expect(items.map((i) => i.id)).toEqual(["turn:t1", "e1", "c1", "turn:t2", "e2"]);
  });

  it("places a CLI turn (no step) by time, and an unplaced one at the end", async () => {
    const { buildItems } = await import("./step-items");
    const items = buildItems({
      events: [
        ev("o1", "task.owner_message", { text: "быстрее" }, "2026-12-04T10:00:03Z"),
        ev("x1", "agent.codex_step", { kind: "command", title: "ls" }, "2026-12-04T10:00:05Z"),
      ],
      calls: [],
      turns: [turn("t1", 1, null, "2026-12-04T10:00:02Z"), turn("t2", 2, null, "2026-12-04T10:00:30Z")],
      result: null,
    });
    // the owner's note never takes a turn's place: the turn goes before the CLI's step
    expect(items.map((i) => i.id)).toEqual(["o1", "turn:t1", "x1", "turn:t2"]);
  });
});
