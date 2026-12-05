import { describe, expect, it } from "vitest";

import { assignDropped, LONG_PRESS_MS, moved, press, released, type RunAgent } from "./roster-drag";

function recorder() {
  const calls: { agentId: string; title: string }[] = [];
  const run: RunAgent = async (agentId, body) => {
    calls.push({ agentId, title: body.title });
    return { id: "task-1" };
  };
  return { calls, run };
}

describe("dragging an agent onto the office", () => {
  it("mouse: drag onto the map → prompt → a task for that agent", async () => {
    const p = press("mouse", 10, 10, 0);
    expect(moved(p, 12, 11, 20)).toBe("wait");
    expect(moved(p, 60, 80, 40)).toBe("drag");
    p.dragging = true;
    expect(released(p, true)).toBe("drop");

    const { calls, run } = recorder();
    expect(await assignDropped({ agentId: "a1", name: "Кодер" }, "  Почини тесты  ", run)).toBe("task");
    expect(calls).toEqual([{ agentId: "a1", title: "Почини тесты" }]);
  });

  it("«Без задачи» (or an empty title) creates no task: the agent strolls in the office", async () => {
    const { calls, run } = recorder();
    expect(await assignDropped({ agentId: "a1", name: "Кодер" }, "   ", run)).toBe("idle");
    expect(calls).toEqual([]);
  });

  it("dropped outside the map: nothing happens", () => {
    const p = { ...press("mouse", 0, 0, 0), dragging: true };
    expect(released(p, false)).toBe("cancel");
  });

  it("touch: moving before the long press scrolls the row; holding picks the agent up", () => {
    const early = press("touch", 0, 0, 0);
    expect(moved(early, 30, 0, 100)).toBe("scroll");
    const held = press("touch", 0, 0, 0);
    expect(moved(held, 2, 1, LONG_PRESS_MS - 1)).toBe("wait");
    expect(moved(held, 40, 90, LONG_PRESS_MS + 10)).toBe("drag");
  });

  it("a tap without moving opens the agent", () => {
    expect(released(press("touch", 0, 0, 0), true)).toBe("tap");
    expect(released(press("mouse", 0, 0, 0), false)).toBe("tap");
  });

  it("a failed task request is not swallowed", async () => {
    const run: RunAgent = async () => {
      throw new Error("agent_busy");
    };
    await expect(assignDropped({ agentId: "a1", name: "Кодер" }, "x", run)).rejects.toThrow("agent_busy");
  });
});
