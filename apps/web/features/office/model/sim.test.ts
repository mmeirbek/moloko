import { describe, expect, it } from "vitest";

import { LAYOUTS } from "./layout";
import { frameOf, OfficeSim, type SimAgent } from "./sim";
import { behaviourFor, type OfficeState } from "./state";

const agent = (id: string, state: OfficeState): SimAgent => ({ id, state, behaviour: behaviourFor(state) });
const run = (sim: OfficeSim, seconds: number) => {
  for (let t = 0; t < seconds; t += 0.05) sim.step(0.05);
};

describe("the office simulation", () => {
  it("on first load puts everyone straight in place: working at a desk, done on a sofa", () => {
    const sim = new OfficeSim(LAYOUTS.wide);
    sim.sync([agent("w", "working"), agent("d", "done")]);
    const w = sim.chars.get("w")!;
    const desk = LAYOUTS.wide.desks[sim.deskOf("w")!]!;
    expect({ col: w.col, row: w.row, pose: w.pose, dir: w.dir }).toEqual({ col: desk.col, row: desk.row, pose: "type", dir: "up" });
    const d = sim.chars.get("d")!;
    expect(LAYOUTS.wide.lounge.some((s) => s.col === d.col && s.row === d.row)).toBe(true);
    expect(d.pose).toBe("sit");
  });

  it("an agent keeps its desk; a new one takes the next free desk", () => {
    const sim = new OfficeSim(LAYOUTS.tall);
    sim.sync([agent("a", "idle"), agent("b", "idle")]);
    const a = sim.deskOf("a");
    sim.sync([agent("b", "idle"), agent("a", "working"), agent("c", "working")]);
    expect(sim.deskOf("a")).toBe(a);
    expect(new Set([sim.deskOf("a"), sim.deskOf("b"), sim.deskOf("c")]).size).toBe(3);
  });

  it("walks tile by tile to the owner's desk when it needs the owner, and lines up in order", () => {
    const sim = new OfficeSim(LAYOUTS.wide);
    sim.sync([agent("a", "working"), agent("b", "working")]);
    sim.sync([agent("a", "needsOwner"), agent("b", "working")]);
    sim.sync([agent("a", "needsOwner"), agent("b", "needsOwner")]);
    expect(sim.chars.get("a")!.pose).toBe("walk");
    run(sim, 20);
    const [first, second] = LAYOUTS.wide.queue;
    expect(sim.chars.get("a")).toMatchObject({ col: first!.col, row: first!.row, pose: "raise", dir: "down" });
    expect(sim.chars.get("b")).toMatchObject({ col: second!.col, row: second!.row, pose: "raise" });
    expect(sim.waiting()).toEqual(["a", "b"]);
    // the first is answered: the second moves up the line
    sim.sync([agent("a", "working"), agent("b", "needsOwner")]);
    run(sim, 20);
    expect(sim.chars.get("b")).toMatchObject({ col: first!.col, row: first!.row });
    expect(sim.chars.get("a")!.pose).toBe("type");
  });

  it("finishing a task throws confetti and sends the agent to the lounge", () => {
    const sim = new OfficeSim(LAYOUTS.wide);
    sim.sync([agent("a", "working")]);
    sim.sync([agent("a", "done")]);
    expect(sim.effects).toHaveLength(1);
    run(sim, 25);
    const a = sim.chars.get("a")!;
    expect(LAYOUTS.wide.lounge.some((s) => s.col === a.col && s.row === a.row)).toBe(true);
    expect(a.pose).toBe("sit");
    expect(sim.effects).toHaveLength(0); // it faded
  });

  it("idle agents stroll and stop, never leaving the floor", () => {
    const sim = new OfficeSim(LAYOUTS.tall);
    sim.sync([agent("i", "idle")]);
    const seen = new Set<string>();
    for (let k = 0; k < 600; k++) {
      sim.step(0.05);
      const c = sim.chars.get("i")!;
      seen.add(`${c.col},${c.row}`);
      if (c.path.length === 0) expect(sim.grid.blocked[c.row]![c.col]).toBe(false);
    }
    expect(seen.size).toBeGreaterThan(2);
  });

  it("more agents than desks: the extra one stands instead of sharing a chair", () => {
    const sim = new OfficeSim(LAYOUTS.wide);
    const many = Array.from({ length: 9 }, (_, i) => agent(`a${i}`, "working"));
    sim.sync(many);
    expect(sim.deskOf("a8")).toBeUndefined();
    expect(sim.chars.get("a8")!.pose).toBe("stand");
  });

  it("animates walking, typing and reading; a paused agent holds its frame", () => {
    expect([0, 0.15, 0.3, 0.45].map((t) => frameOf("walk", t))).toEqual([0, 1, 2, 1]);
    expect([0, 0.3].map((t) => frameOf("type", t))).toEqual([3, 4]);
    expect(frameOf("type", 0.3, false)).toBe(3);
    expect(frameOf("read", 0.6)).toBe(6);
    expect(frameOf("sit", 5)).toBe(7);
  });
});
