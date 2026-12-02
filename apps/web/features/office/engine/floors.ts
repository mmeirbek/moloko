/**
 * Zones you can read from the floor: carpet tiles under the work islands, a tiled kitchen, a
 * low fence around the cow's meadow. Without them the office is one big wooden floor with
 * furniture scattered on it. Painted onto the base layer (decor.ts) over the oak; places come
 * from the floor plan's letters, so moving the desks moves the carpet with them.
 */
import { TILE, tilesOf } from "./map";

type Ctx = CanvasRenderingContext2D;

function rect(ctx: Ctx, color: string, x: number, y: number, w: number, h: number): void {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, w, h);
}

const SHADOW = "rgba(12,16,36,0.12)";

/** The bounding box of every tile with one of these letters, in pixels. */
function bounds(letters: string): { x: number; y: number; w: number; h: number } | null {
  const tiles = [...letters].flatMap((l) => tilesOf(l));
  if (tiles.length === 0) return null;
  const x = Math.min(...tiles.map((t) => t.col)) * TILE;
  const y = Math.min(...tiles.map((t) => t.row)) * TILE;
  return { x, y, w: (Math.max(...tiles.map((t) => t.col)) + 1) * TILE - x, h: (Math.max(...tiles.map((t) => t.row)) + 1) * TILE - y };
}

export function paintZones(ctx: Ctx): void {
  paintWorkCarpet(ctx);
  paintKitchenTiles(ctx);
  paintNookRug(ctx);
  paintFence(ctx);
}

/** Warm grey carpet tiles under the desks and their chairs, with a darker edge. */
function paintWorkCarpet(ctx: Ctx): void {
  const desks = bounds("D");
  if (!desks) return;
  const x = desks.x - 8;
  const y = desks.y - 6;
  const w = desks.w + 16;
  const h = desks.h + TILE + 14; // the chairs below the last row of desks
  rect(ctx, SHADOW, x + 1, y + 1, w, h);
  rect(ctx, "#a8a596", x, y, w, h);
  for (let ty = y + 1; ty < y + h - 1; ty += 8) {
    for (let tx = x + 1; tx < x + w - 1; tx += 8) {
      const odd = ((tx - x) / 8 + (ty - y) / 8) % 2 === 1;
      const tw = Math.min(8, x + w - 1 - tx);
      const th = Math.min(8, y + h - 1 - ty);
      rect(ctx, odd ? "#bdb9a8" : "#c4c0af", tx, ty, tw, th);
      // the pile runs one way on one tile, across on the next
      if (odd) for (let k = 1; k < th; k += 3) rect(ctx, "#b6b2a1", tx, ty + k, tw, 1);
      else for (let k = 1; k < tw; k += 3) rect(ctx, "#bcb8a7", tx + k, ty, 1, th);
    }
  }
}

/** Cream and oat tiles under the kitchen: the counter, the fridge and the cafe table. */
function paintKitchenTiles(ctx: Ctx): void {
  const kitchen = bounds("kMFOu");
  if (!kitchen) return;
  const x = kitchen.x - 8;
  const y = kitchen.y - 8;
  const w = kitchen.w + 16;
  const h = kitchen.y + kitchen.h - y;
  for (let ty = y; ty < y + h; ty += 8) {
    for (let tx = x; tx < x + w; tx += 8) {
      const odd = ((tx - x) / 8 + (ty - y) / 8) % 2 === 1;
      rect(ctx, odd ? "#e2d7c0" : "#eee6d4", tx, ty, Math.min(8, x + w - tx), Math.min(8, y + h - ty));
    }
  }
  rect(ctx, "#cbbd9f", x, y, w, 1);
  rect(ctx, "#cbbd9f", x, y, 1, h);
  rect(ctx, "#cbbd9f", x + w - 1, y, 1, h);
}

/** A round woven rug under the reading nook (the armchairs and their side table). */
function paintNookRug(ctx: Ctx): void {
  const nook = bounds("an");
  if (!nook) return;
  const cx = nook.x + nook.w / 2;
  const cy = nook.y + nook.h / 2 + 3;
  const rx = nook.w / 2 + 14;
  const ry = 15;
  const rings = ["#a55a43", "#e7d8bd", "#c99a6f", "#e7d8bd", "#93a487", "#efe3cb"];
  rings.forEach((color, i) => {
    const sx = rx - i * 3;
    const sy = ry - i * 2;
    for (let dy = -sy; dy <= sy; dy++) {
      const half = Math.round(sx * Math.sqrt(1 - (dy * dy) / (sy * sy)));
      if (i === 0) rect(ctx, SHADOW, cx - half + 1, cy + dy + 1, half * 2, 1);
      rect(ctx, color, cx - half, cy + dy, half * 2, 1);
    }
  });
}

/** A white post-and-rail fence around the meadow; the west side is open in the middle. */
function paintFence(ctx: Ctx): void {
  const meadow = bounds("GH");
  if (!meadow) return;
  const { x, y, w, h } = meadow;
  const rail = (x0: number, y0: number, length: number) => {
    rect(ctx, SHADOW, x0, y0 + 3, length, 1);
    rect(ctx, "#f5ecd6", x0, y0, length, 1);
    rect(ctx, "#d8c8a2", x0, y0 + 1, length, 1);
    for (let px = x0; px <= x0 + length - 2; px += 8) {
      rect(ctx, "#f5ecd6", px, y0 - 2, 2, 5);
      rect(ctx, "#d8c8a2", px + 1, y0 - 2, 1, 5);
    }
  };
  rail(x, y + 2, w);
  rail(x, y + h - 2, w);
  // the west side: posts and rails down to the gap, then again below it
  const gapFrom = y + TILE;
  const gapTo = y + h - TILE;
  for (const [from, to] of [
    [y + 2, gapFrom],
    [gapTo, y + h - 2],
  ] as const) {
    rect(ctx, "#f5ecd6", x, from, 1, to - from);
    rect(ctx, "#d8c8a2", x + 1, from, 1, to - from);
    rect(ctx, "#f5ecd6", x - 1, to - 3, 3, 3);
  }
}
