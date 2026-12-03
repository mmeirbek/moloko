import { describe, expect, it } from "vitest";

import { characterZ, gridOf, LAYOUTS, layoutFor, pathTo, pieceZ, SPRITES, TILE, walkable } from "./layout";
import { findPath } from "./path";

describe("A* on the tile grid", () => {
  const open = (blocked: string[]) => (c: number, r: number) => blocked[r]?.[c] === ".";
  it("finds the shortest 4-direction path around a wall", () => {
    const map = ["....", ".##.", "...."];
    const path = findPath({ col: 0, row: 1 }, { col: 3, row: 1 }, open(map))!;
    expect(path[0]).toEqual({ col: 0, row: 1 });
    expect(path.at(-1)).toEqual({ col: 3, row: 1 });
    expect(path).toHaveLength(6);
    for (let i = 1; i < path.length; i++) {
      const d = Math.abs(path[i]!.col - path[i - 1]!.col) + Math.abs(path[i]!.row - path[i - 1]!.row);
      expect(d).toBe(1);
    }
  });
  it("gives up when the goal is walled in", () => {
    expect(findPath({ col: 0, row: 0 }, { col: 3, row: 2 }, open(["....", ".#.#", "..#."]))).toBeNull();
  });
});

describe.each(Object.values(LAYOUTS))("the $name office", (layout) => {
  const g = gridOf(layout);
  const entrance = g.floor[0]!;

  it("is a rectangle with every piece inside", () => {
    expect(layout.tiles).toHaveLength(layout.rows);
    for (const line of layout.tiles) expect(line).toHaveLength(layout.cols);
    for (const p of layout.pieces) {
      const s = SPRITES[p.sprite];
      expect(p.col + s.w, p.sprite).toBeLessThanOrEqual(layout.cols);
      expect(p.row + s.h, p.sprite).toBeLessThanOrEqual(layout.rows);
    }
  });

  it("has 8 desks with a computer each, 8 lounge seats and a line for the owner", () => {
    expect(layout.desks).toHaveLength(8);
    expect(new Set(layout.pieces.filter((p) => p.pc !== undefined).map((p) => p.pc))).toEqual(new Set([0, 1, 2, 3, 4, 5, 6, 7]));
    expect(layout.lounge).toHaveLength(8);
    expect(layout.queue.length).toBeGreaterThanOrEqual(6);
  });

  it("every desk, sofa and place in the line can be walked to", () => {
    for (const seat of [...layout.desks, ...layout.lounge, ...layout.queue]) {
      expect(pathTo(g, entrance, seat), `${seat.col},${seat.row}`).not.toBeNull();
    }
    for (const q of layout.queue) expect(walkable(g, q.col, q.row)).toBe(true);
    // seats are walked to, not through
    for (const seat of [...layout.desks, ...layout.lounge]) expect(walkable(g, seat.col, seat.row)).toBe(false);
  });

  it("idle agents wander on free floor that is all connected", () => {
    for (const f of g.floor) expect(pathTo(g, entrance, f), `${f.col},${f.row}`).not.toBeNull();
  });

  it("draws a seated character over its chair and under a sofa back, a computer over its desk", () => {
    const chair = layout.pieces.find((p) => p.sprite === "CUSHIONED_BENCH")!;
    expect(characterZ(chair.row * TILE + 8)).toBeGreaterThan(pieceZ(chair, layout));
    const back = layout.pieces.find((p) => p.sprite === "SOFA_BACK")!;
    expect(characterZ(back.row * TILE + 8)).toBeLessThan(pieceZ(back, layout));
    const pc = layout.pieces.find((p) => p.pc === 0)!;
    const desk = layout.pieces.find((p) => p.sprite === "DESK_FRONT")!;
    expect(pieceZ(pc, layout)).toBeGreaterThan(pieceZ(desk, layout));
  });
});

describe("choosing the plan", () => {
  it("phones get the tall office, computers and short panels the wide one", () => {
    expect(layoutFor(358, 716).name).toBe("tall");
    expect(layoutFor(1000, 2000).name).toBe("wide");
    expect(layoutFor(400, 200).name).toBe("wide");
  });
});
