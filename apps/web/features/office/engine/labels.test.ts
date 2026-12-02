import { describe, expect, it } from "vitest";

import { visibleLabels, type LabelItem } from "./labels";

const at = (x: number, y: number) => ({ x1: x, y1: y, x2: x + 10, y2: y + 4 });
const item = (kind: LabelItem["kind"], x: number, rank: number, forced = false): LabelItem => ({
  box: at(x, 0),
  kind,
  forced,
  rank,
  y: 0,
});

describe("visibleLabels", () => {
  it("skips a label that overlaps a more important one", () => {
    const approval = item("approval", 0, 500);
    const name = item("name", 5, 10);
    const shown = visibleLabels([name, approval], { all: true });
    expect(shown.has(approval)).toBe(true);
    expect(shown.has(name)).toBe(false);
  });

  it("zoomed out: only approvals and the focused agent", () => {
    const approval = item("approval", 0, 500);
    const caption = item("caption", 20, 300);
    const name = item("name", 40, 10);
    const focused = item("caption", 60, 1201, true);
    const shown = visibleLabels([approval, caption, name, focused], { all: false });
    expect([...shown]).toEqual(expect.arrayContaining([approval, focused]));
    expect(shown.size).toBe(2);
  });

  it("progress captions only for the focused agent; names when zoomed in", () => {
    const caption = item("caption", 0, 300);
    const name = item("name", 20, 10);
    const shown = visibleLabels([caption, name], { all: true });
    expect(shown.has(name)).toBe(true);
    expect(shown.has(caption)).toBe(false);
  });

  it("a focused label shows even when it overlaps", () => {
    const approval = item("approval", 0, 500);
    const focused = item("name", 5, 1200, true);
    const shown = visibleLabels([approval, focused], { all: false });
    expect(shown.has(focused)).toBe(true);
    expect(shown.has(approval)).toBe(false);
  });
});
