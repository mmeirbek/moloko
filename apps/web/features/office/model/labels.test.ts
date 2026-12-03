import { describe, expect, it } from "vitest";

import { labelWidth, placeLabels } from "./labels";

const tag = (id: string, x: number, y: number, priority: number) => ({ id, x, y, w: 60, h: 18, priority });

describe("name tags", () => {
  it("never overlap: the more important one stays", () => {
    const shown = placeLabels([tag("idle", 100, 50, 4), tag("needs", 110, 55, 0), tag("far", 300, 50, 4)], 400);
    expect([...shown.keys()].sort()).toEqual(["far", "needs"]);
  });
  it("stay inside the map", () => {
    expect(placeLabels([tag("edge", 5, 10, 1)], 400).get("edge")).toBe(30);
    expect(placeLabels([tag("edge", 399, 10, 1)], 400).get("edge")).toBe(370);
  });
  it("are as wide as the name, up to a limit", () => {
    expect(labelWidth("Ян")).toBeLessThan(labelWidth("Переводчик"));
    expect(labelWidth("x".repeat(80))).toBe(labelWidth("x".repeat(40)));
  });
});
