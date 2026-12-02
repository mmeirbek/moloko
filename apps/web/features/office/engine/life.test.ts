import { describe, expect, it } from "vitest";

import { chatSpots, LIFE_SPOTS, nextActivity } from "./life";
import { isSeat, walkable } from "./map";
import { FRAMES, POSE_FRAMES } from "./sprites";

const seq = (...values: number[]) => {
  let i = 0;
  return () => values[i++ % values.length]!;
};

describe("a free agent's day", () => {
  it("every place of the routine is somewhere it can stand or sit", () => {
    for (const [kind, spots] of Object.entries(LIFE_SPOTS)) {
      expect(spots.length, kind).toBeGreaterThan(0);
      for (const s of spots) expect(walkable(s.col, s.row) || isSeat(s.col, s.row), `${kind} ${s.col},${s.row}`).toBe(true);
    }
  });

  it("every routine pose has frames", () => {
    for (const pose of ["look", "sip", "sit", "sitRead", "talk", "stretch", "carry", "carrySide", "carryUp", "walkUp", "walkSide"] as const) {
      for (const frame of POSE_FRAMES[pose]) expect(FRAMES[frame], `${pose}: ${frame}`).toBeDefined();
    }
  });

  it("never sends two agents to the same place", () => {
    const taken = new Set(LIFE_SPOTS.coffee.map((s) => `${s.col},${s.row}`));
    for (let i = 0; i < 50; i++) {
      const a = nextActivity(Math.random, { taken, canChat: false });
      if (a?.spot) expect(taken.has(`${a.spot.col},${a.spot.row}`)).toBe(false);
      expect(a?.kind).not.toBe("chat");
    }
  });

  it("a coffee comes back to the desk in the hand", () => {
    const coffee = nextActivity(seq(0, 0.5, 0), { taken: new Set(), canChat: true });
    expect(coffee).toMatchObject({ kind: "coffee", carry: true, pose: "look" });
    expect(coffee!.stay).toBeGreaterThanOrEqual(3500);
  });

  it("stretching and chatting happen where the agent is (no place to walk to)", () => {
    const last = nextActivity(seq(0.999, 0.5), { taken: new Set(), canChat: true });
    expect(last).toMatchObject({ kind: "stretch", spot: null });
  });

  it("two colleagues meet on two free tiles side by side, in the open", () => {
    const [a, b] = chatSpots({ col: 4, row: 5 }, { col: 22, row: 12 }, new Set())!;
    expect(b.col).toBe(a.col + 1);
    expect(b.row).toBe(a.row);
    for (const s of [a, b]) expect(walkable(s.col, s.row)).toBe(true);
  });
});
