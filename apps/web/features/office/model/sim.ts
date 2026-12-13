/**
 * The office's characters: where each one goes, how it walks there and what it does on arrival.
 * No DOM: the canvas draws `chars`, tests drive `sync` + `step`.
 *
 * Movement follows Pixel Agents: tile by tile along an A* path, 48 px/s, four directions; seated
 * poses sit 6 px lower. An agent that gets work picks a random free desk and keeps it until it has
 * nothing to do (idle or done) — owner, 2026-12-05: «садится за случайный свободный стол». Lounge
 * seats and places in the owner's queue are handed out in order and given back when it leaves them.
 */
import { gridOf, pathTo, TILE, type Dir, type Grid, type Layout, type Seat } from "./layout";
import { hash, seeded, variantOf } from "./look";
import type { Cell } from "./path";
import type { Behaviour, OfficeState, Pose } from "./state";

export const WALK_PX_PER_S = 48;
const WALK_FRAME_S = 0.15;
const TYPE_FRAME_S = 0.3;
const READ_FRAME_S = 0.6;
export const SITTING_OFFSET = 6;
/** Idle agents stop for this long (s) between strolls, and stroll at most this far (tiles). */
const IDLE_PAUSE = [2.5, 7] as const;
const STROLL = 7;

export interface SimAgent {
  id: string;
  state: OfficeState;
  behaviour: Behaviour;
}

export interface Char {
  id: string;
  variant: number;
  state: OfficeState;
  behaviour: Behaviour;
  /** pixel position of the feet (tile centre when standing on a tile) */
  x: number;
  y: number;
  col: number;
  row: number;
  /** cells still to walk, the next one first */
  path: Cell[];
  dir: Dir;
  /** what it is doing now: walking, or the target's pose on arrival */
  pose: Pose | "walk";
  anim: number;
  goal: (Seat & { pose: Pose }) | null;
  /** idle: seconds until the next stroll */
  wait: number;
  rand: () => number;
  /** a little hop when tapped (seconds left) */
  hop: number;
}

export interface Effect {
  kind: "confetti";
  x: number;
  y: number;
  t: number;
  seed: number;
}

const center = (cell: number) => cell * TILE + TILE / 2;
const tileKey = (c: { col: number; row: number }) => `${c.col},${c.row}`;

/** Hands out numbered places: first free one, kept until released; -1 when all are taken. */
class Places {
  private byAgent = new Map<string, number>();
  constructor(private size: number) {}
  get(id: string): number | undefined {
    return this.byAgent.get(id);
  }
  take(id: string): number {
    const had = this.byAgent.get(id);
    if (had !== undefined) return had;
    const used = new Set(this.byAgent.values());
    for (let i = 0; i < this.size; i++) {
      if (!used.has(i)) {
        this.byAgent.set(id, i);
        return i;
      }
    }
    return -1;
  }
  /** A random free place (`rand` in [0, 1)), or the one it already has. */
  takeRandom(id: string, rand: () => number): number {
    const had = this.byAgent.get(id);
    if (had !== undefined) return had;
    const used = new Set(this.byAgent.values());
    const free = Array.from({ length: this.size }, (_, i) => i).filter((i) => !used.has(i));
    if (free.length === 0) return -1;
    const i = free[Math.floor(rand() * free.length)]!;
    this.byAgent.set(id, i);
    return i;
  }
  release(id: string): void {
    this.byAgent.delete(id);
  }
}

export class OfficeSim {
  readonly grid: Grid;
  readonly chars = new Map<string, Char>();
  readonly effects: Effect[] = [];
  private desks: Places;
  private lounge: Places;
  /** agents waiting for the owner, in the order they came */
  private queue: string[] = [];
  private synced = false;

  constructor(readonly layout: Layout) {
    this.grid = gridOf(layout);
    this.desks = new Places(layout.desks.length);
    this.lounge = new Places(layout.lounge.length);
  }

  /** The agents to show now. The first call puts everyone in place at once; later ones walk. */
  sync(agents: SimAgent[]): void {
    const seen = new Set(agents.map((a) => a.id));
    for (const id of [...this.chars.keys()]) {
      if (seen.has(id)) continue;
      this.chars.delete(id);
      this.desks.release(id);
      this.lounge.release(id);
    }
    this.queue = this.queue.filter((id) => seen.has(id) && agents.find((a) => a.id === id)?.state === "needsOwner");
    for (const a of agents) {
      if (a.state === "idle" || a.state === "done") this.desks.release(a.id);
      if (a.state === "needsOwner" && !this.queue.includes(a.id)) this.queue.push(a.id);
      if (a.behaviour.place !== "lounge") this.lounge.release(a.id);
    }
    for (const a of agents) {
      let c = this.chars.get(a.id);
      const fresh = !c;
      if (!c) {
        c = this.spawn(a);
        this.chars.set(a.id, c);
      }
      const was = fresh ? a.state : c.state;
      c.state = a.state;
      c.behaviour = a.behaviour;
      const goal = this.goalOf(c);
      if (this.synced && was !== "done" && a.state === "done") {
        this.effects.push({ kind: "confetti", x: c.x, y: c.y - 24, t: 0, seed: hash(a.id + c.x) });
      }
      if (!this.synced) {
        if (goal) this.place(c, goal);
      } else if (goal && (!c.goal || tileKey(goal) !== tileKey(c.goal) || goal.pose !== c.goal.pose)) {
        this.walkTo(c, goal);
      } else if (!goal && c.goal) {
        c.goal = null; // now idle: strolls from where it is
        if (c.pose !== "walk") c.pose = "stand";
        c.wait = 0.5 + c.rand() * 2;
      }
    }
    // the first non-empty office is put in place at once (the store starts empty before the snapshot)
    if (agents.length > 0) this.synced = true;
  }

  /** Advance the world by `dt` seconds. */
  step(dt: number): void {
    for (const c of this.chars.values()) {
      c.anim += dt;
      if (c.hop > 0) c.hop = Math.max(0, c.hop - dt);
      if (c.path.length > 0) this.walk(c, dt);
      else if (!c.goal && c.behaviour.place === "wander") this.idle(c, dt);
    }
    for (const e of this.effects) e.t += dt;
    while (this.effects.length && this.effects[0]!.t > 1.6) this.effects.shift();
  }

  /** Something moves smoothly (a walk, a hop, confetti), so the canvas needs every frame. */
  moving(): boolean {
    if (this.effects.length > 0) return true;
    for (const c of this.chars.values()) if (c.path.length > 0 || c.hop > 0) return true;
    return false;
  }

  /** The desk index of an agent (its computer), if it has one. */
  deskOf(id: string): number | undefined {
    const i = this.desks.get(id);
    return i === undefined || i < 0 ? undefined : i;
  }

  /** Who waits for the owner, in order. */
  waiting(): string[] {
    return [...this.queue];
  }

  hop(id: string): void {
    const c = this.chars.get(id);
    if (c) c.hop = 0.35;
  }

  private spawn(a: SimAgent): Char {
    const rand = seeded(hash(a.id));
    const start = this.synced ? this.entrance() : this.grid.floor[hash(a.id) % this.grid.floor.length]!;
    return {
      id: a.id,
      variant: variantOf(a.id),
      state: a.state,
      behaviour: a.behaviour,
      x: center(start.col),
      y: center(start.row),
      col: start.col,
      row: start.row,
      path: [],
      dir: "down",
      pose: "stand",
      anim: rand() * 10,
      goal: null,
      wait: rand() * 3,
      rand,
      hop: 0,
    };
  }

  /** New agents walk in from the bottom of the work room. */
  private entrance(): Cell {
    const { floor } = this.grid;
    const lowest = Math.max(...floor.filter((f) => this.layout.tiles[f.row]![f.col] === "w").map((f) => f.row));
    const row = floor.filter((f) => f.row === lowest && this.layout.tiles[f.row]![f.col] === "w");
    return row[Math.floor(row.length / 2)] ?? floor[0]!;
  }

  private goalOf(c: Char): (Seat & { pose: Pose }) | null {
    const b = c.behaviour;
    switch (b.place) {
      case "desk": {
        const i = this.desks.takeRandom(c.id, c.rand);
        if (i >= 0) return { ...this.layout.desks[i]!, pose: b.pose };
        return { ...this.spare(c.id, "w"), pose: "stand" };
      }
      case "owner": {
        const i = this.queue.indexOf(c.id);
        const spot = this.layout.queue[i];
        return spot ? { ...spot, pose: "raise" } : { ...this.spare(c.id, "w"), pose: "raise" };
      }
      case "lounge": {
        const i = this.lounge.take(c.id);
        if (i >= 0) return { ...this.layout.lounge[i]!, pose: b.pose };
        return { ...this.spare(c.id, "c"), pose: "stand" };
      }
      case "wander":
        return null;
    }
  }

  /** A free floor tile of a room for someone without a place of their own (more agents than places). */
  private spare(id: string, room: string): Seat {
    const tiles = this.grid.floor.filter((f) => this.layout.tiles[f.row]![f.col] === room);
    const t = tiles[hash(id) % tiles.length] ?? this.grid.floor[0]!;
    return { ...t, facing: "down" };
  }

  private place(c: Char, goal: Seat & { pose: Pose }): void {
    c.col = goal.col;
    c.row = goal.row;
    c.x = center(goal.col);
    c.y = center(goal.row);
    c.path = [];
    c.goal = goal;
    c.dir = goal.facing;
    c.pose = goal.pose;
  }

  private walkTo(c: Char, goal: Seat & { pose: Pose }): void {
    c.goal = goal;
    const from = c.path[0] ?? { col: c.col, row: c.row };
    // finish the step in progress, then follow the new path
    const path = pathTo(this.grid, from, goal);
    if (!path) {
      this.place(c, goal); // nowhere to walk (should not happen): appear there
      return;
    }
    c.path = c.path.length ? [c.path[0]!, ...path.slice(1)] : path.slice(1);
    if (c.path.length === 0) {
      c.dir = goal.facing;
      c.pose = goal.pose;
    } else c.pose = "walk";
  }

  private walk(c: Char, dt: number): void {
    let budget = WALK_PX_PER_S * dt;
    c.pose = "walk";
    while (budget > 0 && c.path.length > 0) {
      const next = c.path[0]!;
      const tx = center(next.col);
      const ty = center(next.row);
      const dx = tx - c.x;
      const dy = ty - c.y;
      if (dx !== 0 || dy !== 0) c.dir = Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "right" : "left") : dy > 0 ? "down" : "up";
      const dist = Math.abs(dx) + Math.abs(dy);
      if (dist <= budget) {
        c.x = tx;
        c.y = ty;
        c.col = next.col;
        c.row = next.row;
        c.path.shift();
        budget -= dist;
      } else {
        c.x += Math.sign(dx) * Math.min(Math.abs(dx), budget);
        c.y += Math.sign(dy) * Math.min(Math.abs(dy), budget);
        budget = 0;
      }
    }
    if (c.path.length === 0) {
      if (c.goal) {
        c.dir = c.goal.facing;
        c.pose = c.goal.pose;
      } else {
        c.pose = "stand";
        c.wait = IDLE_PAUSE[0] + c.rand() * (IDLE_PAUSE[1] - IDLE_PAUSE[0]);
      }
    }
  }

  private idle(c: Char, dt: number): void {
    c.pose = "stand";
    c.wait -= dt;
    if (c.wait > 0) return;
    const near = this.grid.floor.filter(
      (f) => Math.abs(f.col - c.col) + Math.abs(f.row - c.row) <= STROLL && (f.col !== c.col || f.row !== c.row),
    );
    const pick = near[Math.floor(c.rand() * near.length)];
    const path = pick ? pathTo(this.grid, { col: c.col, row: c.row }, pick) : null;
    if (path && path.length > 1) {
      c.path = path.slice(1);
      c.pose = "walk";
    } else {
      c.wait = 1;
    }
  }
}

/** The sheet frame (0–7) to draw for a character at time `anim`. */
export function frameOf(pose: Char["pose"], anim: number, animated = true): number {
  switch (pose) {
    case "walk":
      return [0, 1, 2, 1][Math.floor(anim / WALK_FRAME_S) % 4]!;
    case "type":
      return animated ? [3, 4][Math.floor(anim / TYPE_FRAME_S) % 2]! : 3;
    case "read":
      return animated ? [5, 6][Math.floor(anim / READ_FRAME_S) % 2]! : 5;
    case "sit":
      return 7;
    case "raise":
    case "stand":
      return 1;
  }
}

export function isSeated(pose: Char["pose"]): boolean {
  return pose === "type" || pose === "read" || pose === "sit";
}
