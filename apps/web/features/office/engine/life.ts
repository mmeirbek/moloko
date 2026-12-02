/**
 * What a free agent does between tasks, like a person at work (owner: «они должны двигаться как
 * реальные сотрудники»): gets a coffee and carries it back, drinks at the water cooler, reads on
 * the sofa, browses the shelves, looks out of the window, chats with a colleague, stretches at its
 * desk. Only idle (and just-finished) agents do this; any task brings them back at once. The
 * places come from the floor plan (map.ts), so moving furniture moves the routine with it. Pure:
 * tested. The scene only plays what this returns.
 */
import { LAYOUT, TILE, tilesOf, walkable, type Spot } from "./map";

export type LifePose = "look" | "sip" | "sit" | "sitRead" | "talk" | "stretch";
export type ActivityKind =
  | "coffee"
  | "cooler"
  | "cafe"
  | "printer"
  | "armchair"
  | "whiteboard"
  | "sofa"
  | "bench"
  | "shelf"
  | "window"
  | "chat"
  | "stretch";

export interface Activity {
  kind: ActivityKind;
  /** where to go; null = stays at its desk */
  spot: Spot | null;
  pose: LifePose;
  /** how long it stays there, ms */
  stay: number;
  /** walks back holding a mug, and sips it at the desk */
  carry: boolean;
}

const WINDOW_SPANS: { from: number; to: number }[] = [
  { from: 2, to: 6 },
  { from: 23, to: 26 },
  { from: 36, to: 38 },
];

/** Floor tiles next to a piece of furniture, facing it. */
function infront(letter: string, facing: Spot["facing"], dRow: number, dCol = 0): Spot[] {
  const out: Spot[] = [];
  for (const t of tilesOf(letter)) {
    const spot = { col: t.col + dCol, row: t.row + dRow, facing };
    if (walkable(spot.col, spot.row) && !out.some((s) => s.col === spot.col && s.row === spot.row)) out.push(spot);
  }
  return out;
}

export const LIFE_SPOTS: Record<Exclude<ActivityKind, "chat" | "stretch">, Spot[]> = {
  coffee: [...infront("M", "down", -1), ...infront("C", "up", 1)],
  cafe: tilesOf("u").map((t) => ({ ...t, facing: "down" })),
  printer: infront("Y", "down", -1),
  armchair: tilesOf("a").map((t) => ({ ...t, facing: "down" })),
  whiteboard: infront("V", "up", 1),
  cooler: [...infront("W", "down", -1), ...infront("W", "down", 0, -1), ...infront("W", "down", 0, 1)],
  sofa: tilesOf("S").map((t) => ({ ...t, facing: "down" })),
  bench: tilesOf("b").map((t) => ({ ...t, facing: "down" })),
  shelf: infront("K", "up", 1),
  window: WINDOW_SPANS.flatMap(({ from, to }) =>
    Array.from({ length: to - from + 1 }, (_, i) => ({ col: from + i, row: 2, facing: "up" as const })),
  ).filter((s) => walkable(s.col, s.row)),
};

/** How likely each thing is, out of the total, and how long it lasts (ms). */
const ROUTINE: { kind: ActivityKind; weight: number; stay: [number, number]; pose: LifePose; carry?: boolean }[] = [
  { kind: "coffee", weight: 4, stay: [3500, 6000], pose: "look", carry: true },
  { kind: "cooler", weight: 2, stay: [4000, 8000], pose: "sip" },
  { kind: "cafe", weight: 2, stay: [9000, 18000], pose: "sip" },
  { kind: "printer", weight: 1, stay: [3000, 6000], pose: "look" },
  { kind: "armchair", weight: 2, stay: [12000, 25000], pose: "sitRead" },
  { kind: "whiteboard", weight: 2, stay: [6000, 11000], pose: "look" },
  { kind: "sofa", weight: 2, stay: [14000, 30000], pose: "sitRead" },
  { kind: "bench", weight: 1, stay: [8000, 16000], pose: "sit" },
  { kind: "shelf", weight: 2, stay: [5000, 10000], pose: "look" },
  { kind: "window", weight: 2, stay: [6000, 12000], pose: "look" },
  { kind: "chat", weight: 3, stay: [7000, 13000], pose: "talk" },
  { kind: "stretch", weight: 2, stay: [2200, 3200], pose: "stretch" },
];

export interface LifeContext {
  /** "col,row" of places someone already stands on or heads for */
  taken: Set<string>;
  /** a colleague free to chat right now */
  canChat: boolean;
}

const key = (s: { col: number; row: number }) => `${s.col},${s.row}`;

/** The next thing a free agent does; `random` in [0, 1). Null = nothing free, stay put. */
export function nextActivity(random: () => number, ctx: LifeContext): Activity | null {
  const options = ROUTINE.filter((r) => {
    if (r.kind === "chat") return ctx.canChat;
    if (r.kind === "stretch") return true;
    return LIFE_SPOTS[r.kind].some((s) => !ctx.taken.has(key(s)));
  });
  if (options.length === 0) return null;
  const total = options.reduce((sum, r) => sum + r.weight, 0);
  let pick = random() * total;
  const chosen = options.find((r) => (pick -= r.weight) < 0) ?? options.at(-1)!;
  const stay = Math.round(chosen.stay[0] + random() * (chosen.stay[1] - chosen.stay[0]));
  if (chosen.kind === "chat" || chosen.kind === "stretch") {
    return { kind: chosen.kind, spot: null, pose: chosen.pose, stay, carry: false };
  }
  const free = LIFE_SPOTS[chosen.kind].filter((s) => !ctx.taken.has(key(s)));
  const spot = free[Math.floor(random() * free.length)]!;
  return { kind: chosen.kind, spot, pose: chosen.pose, stay, carry: chosen.carry ?? false };
}

/**
 * Two free floor tiles side by side for a chat, roughly between two colleagues (from tile
 * coordinates). The first faces right, the second left. Null when none is free nearby.
 */
export function chatSpots(a: { col: number; row: number }, b: { col: number; row: number }, taken: Set<string>): [Spot, Spot] | null {
  const mid = { col: Math.round((a.col + b.col) / 2), row: Math.round((a.row + b.row) / 2) };
  let best: [Spot, Spot] | null = null;
  let bestDistance = Infinity;
  for (let row = 2; row < LAYOUT.length - 1; row++) {
    for (let col = 1; col < LAYOUT[0]!.length - 2; col++) {
      if (!walkable(col, row) || !walkable(col + 1, row)) continue;
      if (taken.has(key({ col, row })) || taken.has(key({ col: col + 1, row }))) continue;
      // in the open: not squeezed against a desk row (the floor above and below is free)
      if (!walkable(col, row - 1) || !walkable(col + 1, row + 1)) continue;
      const d = Math.abs(col - mid.col) + Math.abs(row - mid.row);
      if (d < bestDistance) {
        bestDistance = d;
        best = [
          { col, row, facing: "down" },
          { col: col + 1, row, facing: "down" },
        ];
      }
    }
  }
  return best;
}

/** Pixels of the world for a spot's position (for tests and the scene). */
export function spotPixels(s: Spot): { x: number; y: number } {
  return { x: s.col * TILE + TILE / 2, y: s.row * TILE + TILE / 2 };
}
