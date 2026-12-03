/**
 * The office floor plans, built from Pixel Agents' furniture (MIT) after their default office:
 * a work room with a wooden floor, desks with CRT computers, bookshelves and plants, and a lounge
 * with sofas around a coffee table. Pure data + derived grids, no DOM.
 *
 * Two plans with the same places: "wide" (rooms side by side, for computers) and "tall" (the
 * lounge under the work room, for phones, so characters stay big on a 390 px screen).
 *
 * Conventions are Pixel Agents': 16 px tiles; a piece is drawn from its top-left tile; its top
 * `bg` footprint rows are background (walkable); characters stand at tile centres.
 */
import { findPath, type Cell } from "./path";

export const TILE = 16;

export type Dir = "down" | "up" | "right" | "left";

export type SpriteName =
  | "DESK_FRONT"
  | "PC_FRONT_OFF"
  | "PC_FRONT_ON_1"
  | "PC_FRONT_ON_2"
  | "PC_FRONT_ON_3"
  | "CUSHIONED_BENCH"
  | "CUSHIONED_CHAIR_FRONT"
  | "SOFA_FRONT"
  | "SOFA_BACK"
  | "SOFA_SIDE"
  | "COFFEE_TABLE"
  | "COFFEE"
  | "DOUBLE_BOOKSHELF"
  | "CLOCK"
  | "PLANT"
  | "PLANT_2"
  | "LARGE_PLANT"
  | "HANGING_PLANT"
  | "LARGE_PAINTING"
  | "SMALL_PAINTING"
  | "SMALL_PAINTING_2"
  | "WHITEBOARD"
  | "BIN"
  | "SMALL_TABLE_FRONT"
  | "CACTUS";

interface SpriteInfo {
  /** footprint in tiles (the sprite is footprint × 16 px) */
  w: number;
  h: number;
  /** top footprint rows that do not block (Pixel Agents' backgroundTiles) */
  bg: number;
  kind: "furniture" | "wall" | "seat" | "seatBack" | "surface" | "desk";
}

export const SPRITES: Record<SpriteName, SpriteInfo> = {
  DESK_FRONT: { w: 3, h: 2, bg: 1, kind: "desk" },
  PC_FRONT_OFF: { w: 1, h: 2, bg: 1, kind: "surface" },
  PC_FRONT_ON_1: { w: 1, h: 2, bg: 1, kind: "surface" },
  PC_FRONT_ON_2: { w: 1, h: 2, bg: 1, kind: "surface" },
  PC_FRONT_ON_3: { w: 1, h: 2, bg: 1, kind: "surface" },
  CUSHIONED_BENCH: { w: 1, h: 1, bg: 0, kind: "seat" },
  CUSHIONED_CHAIR_FRONT: { w: 1, h: 1, bg: 0, kind: "seat" },
  SOFA_FRONT: { w: 2, h: 1, bg: 0, kind: "seat" },
  SOFA_BACK: { w: 2, h: 1, bg: 0, kind: "seatBack" },
  SOFA_SIDE: { w: 1, h: 2, bg: 0, kind: "seat" },
  COFFEE_TABLE: { w: 2, h: 2, bg: 0, kind: "desk" },
  COFFEE: { w: 1, h: 1, bg: 0, kind: "surface" },
  DOUBLE_BOOKSHELF: { w: 2, h: 2, bg: 0, kind: "wall" },
  CLOCK: { w: 1, h: 2, bg: 0, kind: "wall" },
  PLANT: { w: 1, h: 2, bg: 1, kind: "furniture" },
  PLANT_2: { w: 1, h: 2, bg: 1, kind: "furniture" },
  LARGE_PLANT: { w: 2, h: 3, bg: 2, kind: "furniture" },
  HANGING_PLANT: { w: 1, h: 2, bg: 0, kind: "wall" },
  LARGE_PAINTING: { w: 2, h: 2, bg: 0, kind: "wall" },
  SMALL_PAINTING: { w: 1, h: 2, bg: 0, kind: "wall" },
  SMALL_PAINTING_2: { w: 1, h: 2, bg: 0, kind: "wall" },
  WHITEBOARD: { w: 2, h: 2, bg: 0, kind: "wall" },
  BIN: { w: 1, h: 1, bg: 0, kind: "furniture" },
  SMALL_TABLE_FRONT: { w: 2, h: 2, bg: 1, kind: "desk" },
  CACTUS: { w: 1, h: 2, bg: 1, kind: "furniture" },
};

export interface Piece {
  sprite: SpriteName;
  col: number;
  row: number;
  mirror?: boolean;
  /** a computer: the index of the desk it belongs to (its screen follows that desk's agent) */
  pc?: number;
}

export interface Seat {
  col: number;
  row: number;
  facing: Dir;
}

export interface Layout {
  name: "wide" | "tall";
  cols: number;
  rows: number;
  /** ' ' void, '#' wall, 'w' wooden floor, 'c' lounge floor, 'k' checkered floor */
  tiles: string[];
  pieces: Piece[];
  /** the agents' desks (their chair tiles) */
  desks: Seat[];
  /** the owner's chair (nobody sits there) and the line of agents waiting for the owner */
  owner: Seat;
  queue: Seat[];
  /** lounge seats */
  lounge: Seat[];
}

function grid(cols: number, rows: number, tile: (col: number, row: number) => string): string[] {
  return Array.from({ length: rows }, (_, r) => Array.from({ length: cols }, (_, c) => tile(c, r)).join(""));
}

/** A desk at (col, row): the desk, its computer and its chair; the seat faces the screen. */
function desk(col: number, row: number, index: number, pieces: Piece[], seats: Seat[]): void {
  pieces.push({ sprite: "DESK_FRONT", col, row });
  pieces.push({ sprite: "PC_FRONT_OFF", col: col + 1, row, pc: index });
  pieces.push({ sprite: "CUSHIONED_BENCH", col: col + 1, row: row + 2 });
  seats.push({ col: col + 1, row: row + 2, facing: "up" });
}

/** The sofa corner around a coffee table whose top-left tile is (col, row). */
function sofas(col: number, row: number, pieces: Piece[]): Seat[] {
  pieces.push(
    { sprite: "SOFA_FRONT", col, row: row - 1 },
    { sprite: "COFFEE_TABLE", col, row },
    { sprite: "COFFEE", col: col + 1, row: row + 1 },
    { sprite: "SOFA_BACK", col, row: row + 2 },
    { sprite: "SOFA_SIDE", col: col - 1, row },
    { sprite: "SOFA_SIDE", col: col + 2, row, mirror: true },
  );
  return [
    { col, row: row - 1, facing: "down" },
    { col: col + 1, row: row - 1, facing: "down" },
    { col: col - 1, row, facing: "right" },
    { col: col + 2, row, facing: "left" },
    { col, row: row + 2, facing: "up" },
    { col: col + 1, row: row + 2, facing: "up" },
    { col: col - 1, row: row + 1, facing: "right" },
    { col: col + 2, row: row + 1, facing: "left" },
  ];
}

function wide(): Layout {
  const cols = 26;
  const rows = 14;
  const tiles = grid(cols, rows, (c, r) => {
    if (r === 0) return " ";
    if (r === 1 || c === 0 || c === cols - 1) return "#";
    if (c === 16) return r >= 6 && r <= 9 ? "w" : "#";
    if (c < 16) return "w";
    return r >= 10 ? "k" : "c";
  });
  const pieces: Piece[] = [
    { sprite: "HANGING_PLANT", col: 1, row: 0 },
    { sprite: "DOUBLE_BOOKSHELF", col: 3, row: 0 },
    { sprite: "CLOCK", col: 7, row: 0 },
    { sprite: "WHITEBOARD", col: 9, row: 0 },
    { sprite: "DOUBLE_BOOKSHELF", col: 12, row: 0 },
    { sprite: "HANGING_PLANT", col: 15, row: 0 },
    { sprite: "SMALL_PAINTING", col: 18, row: 0 },
    { sprite: "LARGE_PAINTING", col: 20, row: 0 },
    { sprite: "SMALL_PAINTING_2", col: 23, row: 0 },
  ];
  const desks: Seat[] = [];
  [1, 5, 9, 13].forEach((c, i) => desk(c, 3, i, pieces, desks));
  [1, 5, 9, 13].forEach((c, i) => desk(c, 7, i + 4, pieces, desks));
  // the owner's desk: their own chair and a cup of coffee
  pieces.push(
    { sprite: "DESK_FRONT", col: 1, row: 10 },
    { sprite: "PC_FRONT_ON_1", col: 2, row: 10 },
    { sprite: "COFFEE", col: 3, row: 10 },
    { sprite: "CUSHIONED_CHAIR_FRONT", col: 2, row: 12 },
    { sprite: "CACTUS", col: 12, row: 11 },
    { sprite: "PLANT", col: 15, row: 11 },
    { sprite: "BIN", col: 14, row: 12 },
  );
  const lounge = sofas(20, 5, pieces);
  pieces.push(
    { sprite: "PLANT_2", col: 17, row: 2 },
    { sprite: "PLANT", col: 24, row: 2 },
    { sprite: "LARGE_PLANT", col: 17, row: 11 },
    { sprite: "SMALL_TABLE_FRONT", col: 22, row: 11 },
    { sprite: "COFFEE", col: 23, row: 11 },
  );
  const queue = [4, 5, 6, 7, 8, 9, 10].map((col) => ({ col, row: 12, facing: "down" as const }));
  return { name: "wide", cols, rows, tiles, pieces, desks, owner: { col: 2, row: 12, facing: "up" }, queue, lounge };
}

function tall(): Layout {
  const cols = 13;
  const rows = 23;
  const tiles = grid(cols, rows, (c, r) => {
    if (r === 0) return " ";
    if (r === 1 || c === 0 || c === cols - 1) return "#";
    if (r <= 14) return "w";
    return r >= 20 && c >= 8 ? "k" : "c";
  });
  const pieces: Piece[] = [
    { sprite: "HANGING_PLANT", col: 1, row: 0 },
    { sprite: "DOUBLE_BOOKSHELF", col: 2, row: 0 },
    { sprite: "CLOCK", col: 5, row: 0 },
    { sprite: "WHITEBOARD", col: 7, row: 0 },
    { sprite: "HANGING_PLANT", col: 11, row: 0 },
  ];
  const desks: Seat[] = [];
  [1, 5, 9].forEach((c, i) => desk(c, 3, i, pieces, desks));
  [1, 5, 9].forEach((c, i) => desk(c, 7, i + 3, pieces, desks));
  [1, 5].forEach((c, i) => desk(c, 11, i + 6, pieces, desks));
  pieces.push(
    { sprite: "DESK_FRONT", col: 9, row: 11 },
    { sprite: "PC_FRONT_ON_1", col: 10, row: 11 },
    { sprite: "COFFEE", col: 11, row: 11 },
    { sprite: "CUSHIONED_CHAIR_FRONT", col: 10, row: 13 },
  );
  const lounge = sofas(4, 18, pieces);
  pieces.push(
    { sprite: "PLANT_2", col: 1, row: 15 },
    { sprite: "PLANT", col: 11, row: 15 },
    { sprite: "LARGE_PLANT", col: 1, row: 20 },
    { sprite: "SMALL_TABLE_FRONT", col: 9, row: 20 },
    { sprite: "COFFEE", col: 10, row: 20 },
    { sprite: "BIN", col: 11, row: 22 },
  );
  const queue = [11, 10, 9, 8, 7, 6, 5].map((col) => ({ col, row: 14, facing: "down" as const }));
  return { name: "tall", cols, rows, tiles, pieces, desks, owner: { col: 10, row: 13, facing: "up" }, queue, lounge };
}

export const LAYOUTS = { wide: wide(), tall: tall() } as const;

/** Phones and narrow panels get the tall plan. */
export function layoutFor(width: number, height: number): Layout {
  return width < 600 && height >= width * 0.9 ? LAYOUTS.tall : LAYOUTS.wide;
}

// --- derived grids -----------------------------------------------------------------------------

export interface Grid {
  layout: Layout;
  /** blocked by walls, void or furniture */
  blocked: boolean[][];
  /** seat tiles: a character walks *to* one and sits, never through it */
  seats: Set<number>;
  /** free floor where idle agents may wander */
  floor: Cell[];
}

const key = (col: number, row: number) => row * 1000 + col;

export function gridOf(layout: Layout): Grid {
  const blocked = layout.tiles.map((line) => [...line].map((t) => t === " " || t === "#"));
  const seats = new Set<number>();
  for (const p of layout.pieces) {
    const info = SPRITES[p.sprite];
    if (info.kind === "wall" || info.kind === "surface") continue;
    for (let dr = info.bg; dr < info.h; dr++) {
      for (let dc = 0; dc < info.w; dc++) {
        const row = blocked[p.row + dr];
        if (row && p.col + dc < row.length) row[p.col + dc] = true;
        if (info.kind === "seat" || info.kind === "seatBack") seats.add(key(p.col + dc, p.row + dr));
      }
    }
  }
  const reserved = new Set([...layout.queue, layout.owner].map((s) => key(s.col, s.row)));
  const floor: Cell[] = [];
  blocked.forEach((line, row) =>
    line.forEach((b, col) => {
      if (!b && !reserved.has(key(col, row))) floor.push({ col, row });
    }),
  );
  return { layout, blocked, seats, floor };
}

export function walkable(g: Grid, col: number, row: number): boolean {
  return !(g.blocked[row]?.[col] ?? true);
}

/** A walk to `goal`: free floor, plus the goal itself when it is a seat. */
export function pathTo(g: Grid, from: Cell, goal: Cell): Cell[] | null {
  const isGoalSeat = g.seats.has(key(goal.col, goal.row));
  return findPath(from, goal, (col, row) => walkable(g, col, row) || (isGoalSeat && col === goal.col && row === goal.row));
}

/**
 * Draw order of a piece (Pixel Agents' rules): by its bottom edge; a chair under its sitter, a
 * sofa back over its sitter, things on a desk over the desk.
 */
export function pieceZ(p: Piece, layout: Layout): number {
  const info = SPRITES[p.sprite];
  if (info.kind === "seatBack") return (p.row + info.h) * TILE + 1;
  if (info.kind === "seat") return (p.row + 1) * TILE;
  let z = (p.row + info.h) * TILE;
  if (info.kind === "surface") {
    for (const d of layout.pieces) {
      const di = SPRITES[d.sprite];
      if (di.kind !== "desk") continue;
      const on = p.col >= d.col && p.col < d.col + di.w && p.row >= d.row && p.row < d.row + di.h;
      if (on) z = Math.max(z, (d.row + di.h) * TILE + 0.5);
    }
  }
  return z;
}

/** Draw order of a character standing or sitting at a tile. */
export function characterZ(y: number): number {
  return y + TILE / 2 + 0.5;
}
