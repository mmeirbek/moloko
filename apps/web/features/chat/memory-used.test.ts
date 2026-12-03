import type { MemoryOpOut, MemoryUsedOut } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { citable, splitOps, undoable, usedSummary } from "./memory-used";

const used: MemoryUsedOut = {
  facts: [
    { id: "f1", n: 1 },
    { id: "f2", n: 2 },
    { id: "f3", n: 3 },
  ],
  profile: ["about", "help_style"],
  episodes: [{ id: "e1", n: 1 }],
  prefs: [],
  observations: [{ id: "o1" }],
  recall: [
    { type: "conversation", id: "c1", title: "Отпуск", n: 4 },
    { type: "task", id: "t1", title: "Старый ответ" }, // an answer from before numbering
  ],
  ops: [],
};

describe("what an answer used", () => {
  it("sums up only the kinds it used, in a fixed order", () => {
    expect(usedSummary(used)).toEqual([
      { kind: "facts", count: 3 },
      { kind: "profile", count: 2 },
      { kind: "episodes", count: 1 },
      { kind: "observations", count: 1 },
      { kind: "recall", count: 2 },
    ]);
    expect(usedSummary(null)).toEqual([]);
    expect(usedSummary({})).toEqual([]);
  });

  it("can cite facts and numbered recall, never episodes", () => {
    expect([...citable(used)].sort()).toEqual([1, 2, 3, 4]);
    expect(citable(undefined).size).toBe(0);
  });

  it("collapses searches and undoes only changes not undone yet", () => {
    const ops: MemoryOpOut[] = [
      { op: "search", title: "кофе" },
      { op: "remember", title: "Кофе", id: "o1", undo: "m1", undone: false },
      { op: "forget", title: "Чай", id: "o2", undo: "m2", undone: true },
      { op: "search", title: "чай" },
    ];
    const { searches, changes } = splitOps(ops);
    expect(searches.map((o) => o.title)).toEqual(["кофе", "чай"]);
    expect(changes.map((o) => o.op)).toEqual(["remember", "forget"]);
    expect(undoable(ops).map((o) => o.id)).toEqual(["o1"]);
  });
});
