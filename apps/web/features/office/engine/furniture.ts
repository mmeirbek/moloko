/**
 * The office's second wave of furniture, so it looks lived in: a kitchen (counter, coffee machine
 * with steam, fridge, a cafe table with stools), a copy corner (printer, filing cabinets), a
 * server rack with blinking lights, a coffee table and a floor lamp in the lounge, a reading
 * corner with armchairs, and a standing whiteboard. Original pixel
 * art drawn in code (assets/MANIFEST.md); placed from the floor plan's letters (map.ts).
 * Pure drawing and placement; the scene adds the few things that move (steam, lights).
 */
import { PAL, type PropArt, type PropPlacement } from "./decor";

type Placement = Omit<PropPlacement, "art"> & { art: keyof typeof FURNITURE_ART };
import { TILE, tilesOf } from "./map";

type Ctx = CanvasRenderingContext2D;

function rect(ctx: Ctx, color: string, x: number, y: number, w: number, h: number): void {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, w, h);
}

const STEEL = "#c9ccd3";
const STEEL_DARK = "#8d93a1";
const STEEL_HI = "#e9ebef";
const RACK = "#23283d";

function paintCounter(ctx: Ctx): void {
  rect(ctx, PAL.shadow, 0, 21, 16, 2);
  rect(ctx, PAL.birchHi, 0, 0, 16, 2); // worktop
  rect(ctx, PAL.birch, 0, 2, 16, 3);
  rect(ctx, PAL.birchEdge, 0, 5, 16, 1);
  rect(ctx, PAL.walnut, 0, 6, 16, 15); // cupboard
  rect(ctx, PAL.walnutDark, 7, 6, 1, 15);
  rect(ctx, PAL.walnutHi, 1, 7, 5, 1);
  rect(ctx, PAL.walnutHi, 9, 7, 5, 1);
  rect(ctx, PAL.cream3, 5, 12, 1, 3); // handles
  rect(ctx, PAL.cream3, 10, 12, 1, 3);
}

function paintCoffeeMachine(ctx: Ctx): void {
  // the counter under it, then the machine standing on the worktop
  ctx.save();
  ctx.translate(0, 10);
  paintCounter(ctx);
  ctx.restore();
  rect(ctx, PAL.navy, 3, 0, 10, 11);
  rect(ctx, PAL.navy3, 4, 1, 8, 3);
  rect(ctx, PAL.red, 10, 2, 1, 1); // power light
  rect(ctx, STEEL, 5, 5, 6, 1); // spout
  rect(ctx, STEEL_DARK, 7, 6, 2, 1);
  rect(ctx, "#ffffff", 6, 8, 4, 3); // a cup under it
  rect(ctx, "#6b3f22", 7, 8, 2, 1);
}

function paintFridge(ctx: Ctx): void {
  rect(ctx, PAL.shadow, 0, 30, 16, 2);
  rect(ctx, STEEL_DARK, 0, 0, 16, 30);
  rect(ctx, STEEL_HI, 1, 1, 14, 9);
  rect(ctx, STEEL, 1, 11, 14, 18);
  rect(ctx, STEEL_DARK, 1, 10, 14, 1);
  rect(ctx, PAL.navy3, 12, 4, 1, 4);
  rect(ctx, PAL.navy3, 12, 13, 1, 6);
  rect(ctx, PAL.amber, 3, 14, 3, 3); // notes on the door
  rect(ctx, PAL.pink, 7, 16, 3, 3);
  rect(ctx, PAL.mint, 4, 19, 3, 2);
}

function paintCafeTable(ctx: Ctx): void {
  rect(ctx, PAL.shadowSoft, 3, 26, 28, 4);
  rect(ctx, PAL.walnutDark, 15, 16, 3, 11); // post
  rect(ctx, PAL.walnutDark, 10, 26, 13, 2); // foot
  rect(ctx, PAL.walnutDark, 2, 4, 30, 13); // round top: an octagon
  rect(ctx, PAL.walnutTop, 3, 3, 28, 13);
  rect(ctx, PAL.walnutTop, 5, 2, 24, 15);
  rect(ctx, PAL.walnutHi, 6, 3, 18, 1);
  rect(ctx, "#ffffff", 8, 7, 4, 3); // two mugs and a plate
  rect(ctx, "#6b3f22", 9, 7, 2, 1);
  rect(ctx, "#ffffff", 21, 9, 4, 3);
  rect(ctx, PAL.cream, 14, 6, 6, 4);
  rect(ctx, PAL.coral, 15, 7, 2, 2);
}

function paintStool(ctx: Ctx): void {
  rect(ctx, PAL.shadowSoft, 2, 13, 12, 2);
  rect(ctx, PAL.navy3, 7, 7, 2, 7);
  rect(ctx, PAL.navy4, 4, 13, 8, 1);
  rect(ctx, PAL.coral, 3, 4, 10, 4);
  rect(ctx, "#f08c63", 4, 4, 8, 1);
}

function paintPrinter(ctx: Ctx): void {
  rect(ctx, PAL.shadow, 0, 19, 16, 2);
  rect(ctx, STEEL_DARK, 0, 6, 16, 13); // stand
  rect(ctx, STEEL, 1, 7, 14, 5);
  rect(ctx, PAL.navy3, 2, 14, 12, 1);
  rect(ctx, STEEL_HI, 1, 0, 14, 7); // the printer
  rect(ctx, STEEL, 1, 5, 14, 2);
  rect(ctx, PAL.navy, 3, 4, 10, 1);
  rect(ctx, "#ffffff", 4, 1, 8, 3); // paper
  rect(ctx, PAL.grass, 13, 1, 1, 1);
}

function paintCabinets(ctx: Ctx, count: number): void {
  rect(ctx, PAL.shadow, 0, 21, count * TILE, 2);
  for (let i = 0; i < count; i++) {
    const x = i * TILE;
    rect(ctx, STEEL_DARK, x, 0, TILE, 21);
    rect(ctx, STEEL, x + 1, 1, TILE - 2, 19);
    for (const y of [2, 8, 14]) {
      rect(ctx, STEEL_HI, x + 2, y, TILE - 4, 5);
      rect(ctx, STEEL_DARK, x + 6, y + 2, 4, 1);
      rect(ctx, PAL.cream, x + 4, y + 1, 3, 1); // label
    }
  }
  rect(ctx, PAL.sky, 4, -2, 6, 2); // a box of files on top
  rect(ctx, PAL.amber, 20, -3, 8, 3);
}

function paintRack(ctx: Ctx): void {
  rect(ctx, PAL.shadow, 0, 32, 16, 2);
  rect(ctx, PAL.navy, 0, 0, 16, 32);
  rect(ctx, RACK, 1, 1, 14, 30);
  for (let y = 3; y < 30; y += 5) {
    rect(ctx, PAL.navy3, 2, y, 12, 3);
    rect(ctx, PAL.navy2, 2, y + 3, 12, 1);
    rect(ctx, PAL.navy4, 3, y + 1, 5, 1); // vents
  }
}

function paintCoffeeTable(ctx: Ctx): void {
  const w = 3 * TILE - 4;
  rect(ctx, PAL.shadowSoft, 2, 12, w, 3);
  rect(ctx, PAL.walnutDark, 0, 3, w, 8);
  rect(ctx, PAL.walnutTop, 0, 2, w, 7);
  rect(ctx, PAL.walnutHi, 1, 2, w - 2, 1);
  rect(ctx, PAL.walnutDark, 2, 10, 2, 3);
  rect(ctx, PAL.walnutDark, w - 4, 10, 2, 3);
  rect(ctx, PAL.cream, 6, 4, 9, 4); // a magazine
  rect(ctx, PAL.sky, 7, 5, 4, 1);
  rect(ctx, "#ffffff", 22, 4, 3, 3); // a mug
  rect(ctx, PAL.grass, 33, 3, 5, 4); // a little plant
  rect(ctx, PAL.grassDark, 34, 6, 3, 2);
}

function paintLamp(ctx: Ctx): void {
  rect(ctx, PAL.shadowSoft, 1, 29, 10, 2);
  rect(ctx, PAL.navy3, 3, 29, 6, 1);
  rect(ctx, PAL.navy3, 5, 9, 2, 20);
  rect(ctx, PAL.cream3, 1, 0, 10, 2); // shade
  rect(ctx, PAL.cream, 0, 2, 12, 6);
  rect(ctx, PAL.cream2, 0, 7, 12, 2);
}

function paintWhiteboard(ctx: Ctx): void {
  const w = 2 * TILE;
  rect(ctx, PAL.shadowSoft, 3, 30, w - 6, 2);
  rect(ctx, STEEL_DARK, 3, 20, 2, 11); // legs on wheels
  rect(ctx, STEEL_DARK, w - 5, 20, 2, 11);
  rect(ctx, PAL.navy3, 1, 30, 6, 1);
  rect(ctx, PAL.navy3, w - 7, 30, 6, 1);
  rect(ctx, STEEL_DARK, 0, 0, w, 21);
  rect(ctx, "#fbfbf8", 1, 1, w - 2, 18);
  rect(ctx, PAL.sky, 4, 4, 10, 1); // a sketch: boxes and arrows
  rect(ctx, PAL.sky, 4, 4, 1, 5);
  rect(ctx, PAL.sky, 13, 4, 1, 5);
  rect(ctx, PAL.sky, 4, 8, 10, 1);
  rect(ctx, PAL.coral, 15, 6, 6, 1);
  rect(ctx, PAL.coral, 20, 5, 1, 3);
  rect(ctx, PAL.grassDark, 22, 4, 6, 5);
  rect(ctx, PAL.navy4, 4, 12, 18, 1);
  rect(ctx, PAL.navy4, 4, 15, 12, 1);
  rect(ctx, STEEL, 2, 19, w - 4, 1); // marker tray
  rect(ctx, PAL.red, 6, 18, 3, 1);
  rect(ctx, PAL.sky, 10, 18, 3, 1);
}

function paintArmchair(ctx: Ctx): void {
  rect(ctx, PAL.shadowSoft, 1, 14, 15, 3);
  rect(ctx, "#5f7f6a", 0, 2, 16, 13); // sage fabric
  rect(ctx, "#7a9c84", 2, 0, 12, 6); // back
  rect(ctx, "#8db197", 3, 1, 10, 1);
  rect(ctx, "#4c6b57", 0, 5, 3, 9); // arms
  rect(ctx, "#4c6b57", 13, 5, 3, 9);
  rect(ctx, "#86a98f", 3, 7, 10, 5); // seat cushion
  rect(ctx, PAL.walnutDark, 1, 14, 2, 2);
  rect(ctx, PAL.walnutDark, 13, 14, 2, 2);
}

function paintSideTable(ctx: Ctx): void {
  rect(ctx, PAL.shadowSoft, 2, 13, 12, 2);
  rect(ctx, PAL.walnutDark, 7, 5, 2, 9);
  rect(ctx, PAL.walnutDark, 4, 13, 8, 1);
  rect(ctx, PAL.walnutTop, 1, 3, 14, 3);
  rect(ctx, PAL.walnutHi, 2, 3, 12, 1);
  rect(ctx, PAL.cream, 3, 0, 5, 3); // a book and a cup
  rect(ctx, PAL.coral, 3, 2, 5, 1);
  rect(ctx, "#ffffff", 10, 0, 3, 3);
}

/** A long low planter, 4 tiles: an oak box full of leaves, between the work islands and the rest. */
const PLANTER_W = 4 * TILE;
function paintPlanter(ctx: Ctx): void {
  const w = PLANTER_W;
  rect(ctx, PAL.shadow, 1, 21, w, 2);
  // leaves first (the box's rim covers their stems)
  const greens = ["#3f9a35", "#53b443", "#5bbf4a", "#7ed266"];
  for (let i = 0; i < 26; i++) {
    const lx = 2 + Math.floor(noise(i, 3) * (w - 8));
    const ly = 1 + Math.floor(noise(i, 4) * 8);
    const color = greens[Math.floor(noise(i, 5) * greens.length)]!;
    rect(ctx, color, lx, ly + 2, 5, 4);
    rect(ctx, color, lx + 1, ly + 1, 3, 1);
    rect(ctx, "#2f7a2a", lx + 2, ly + 6, 1, 13 - ly);
  }
  for (const [fx, fy, c] of [[11, 3, PAL.pink], [37, 2, "#f7d84a"], [52, 5, "#ffffff"]] as const) {
    rect(ctx, c, fx, fy, 2, 2);
  }
  rect(ctx, PAL.walnutDark, 0, 12, w, 10);
  rect(ctx, PAL.walnut, 1, 13, w - 2, 7);
  rect(ctx, PAL.walnutHi, 0, 12, w, 1);
  for (let px = 15; px < w; px += 16) rect(ctx, PAL.walnutDark, px, 13, 1, 7);
  rect(ctx, "#5a3c26", 1, 20, w - 2, 1);
}

/** Deterministic noise in [0, 1). */
function noise(a: number, b: number): number {
  const h = Math.imul(a + 1, 374761393) ^ Math.imul(b + 7, 668265263);
  return ((Math.imul(h ^ (h >>> 13), 1274126177) >>> 0) % 1000) / 1000;
}

export const FURNITURE_ART: Record<string, PropArt> = {
  planter: { w: PLANTER_W + 1, h: 23, paint: paintPlanter },
  counter: { w: 16, h: 23, paint: paintCounter },
  "coffee-machine": { w: 16, h: 33, paint: paintCoffeeMachine },
  fridge: { w: 16, h: 32, paint: paintFridge },
  "cafe-table": { w: 34, h: 30, paint: paintCafeTable },
  stool: { w: 16, h: 15, paint: paintStool },
  printer: { w: 16, h: 21, paint: paintPrinter },
  cabinets: { w: 3 * TILE, h: 23, paint: (ctx) => paintCabinets(ctx, 3) },
  rack: { w: 16, h: 34, paint: paintRack },
  "coffee-table": { w: 3 * TILE - 2, h: 15, paint: paintCoffeeTable },
  lamp: { w: 12, h: 31, paint: paintLamp },
  whiteboard: { w: 2 * TILE, h: 32, paint: paintWhiteboard },
  armchair: { w: 16, h: 17, paint: paintArmchair },
  "side-table": { w: 16, h: 15, paint: paintSideTable },
  steam: {
    w: 6,
    h: 8,
    paint: (ctx) => {
      rect(ctx, "rgba(255,255,255,0.55)", 2, 6, 2, 2);
      rect(ctx, "rgba(255,255,255,0.45)", 1, 3, 2, 2);
      rect(ctx, "rgba(255,255,255,0.3)", 3, 0, 2, 2);
    },
  },
  led: { w: 1, h: 1, paint: (ctx) => rect(ctx, "#ffffff", 0, 0, 1, 1) },
  "lamp-glow": {
    w: 40,
    h: 40,
    paint: (ctx) => {
      for (let r = 20; r > 0; r -= 4) {
        ctx.fillStyle = `rgba(255,214,140,${0.05 + (20 - r) * 0.008})`;
        ctx.beginPath();
        ctx.arc(20, 20, r, 0, Math.PI * 2);
        ctx.fill();
      }
    },
  },
};

const bottom = (row: number) => (row + 1) * TILE;

/** Where the furniture stands (top-left and depth), from the floor plan. */
export function furniturePlacements(): Placement[] {
  const out: Placement[] = [];
  for (const t of tilesOf("E").filter((e, i, all) => all[i - 1]?.col !== e.col - 1 || all[i - 1]?.row !== e.row)) {
    out.push({ art: "planter", x: t.col * TILE, y: bottom(t.row) - 22, depth: bottom(t.row) });
  }
  for (const t of tilesOf("k")) out.push({ art: "counter", x: t.col * TILE, y: bottom(t.row) - 23, depth: bottom(t.row) });
  for (const t of tilesOf("M")) {
    out.push({ art: "coffee-machine", x: t.col * TILE, y: bottom(t.row) - 33, depth: bottom(t.row) });
  }
  const fridge = tilesOf("F").at(-1);
  if (fridge) out.push({ art: "fridge", x: fridge.col * TILE, y: bottom(fridge.row) - 32, depth: bottom(fridge.row) });
  const table = tilesOf("O")[0];
  if (table) out.push({ art: "cafe-table", x: table.col * TILE - 1, y: table.row * TILE + 2, depth: bottom(table.row + 1) - 2 });
  for (const t of tilesOf("u")) out.push({ art: "stool", x: t.col * TILE, y: t.row * TILE + 4, depth: t.row * TILE + 8 });
  for (const t of tilesOf("Y")) out.push({ art: "printer", x: t.col * TILE, y: bottom(t.row) - 21, depth: bottom(t.row) });
  const cabinets = tilesOf("Z")[0];
  if (cabinets) out.push({ art: "cabinets", x: cabinets.col * TILE, y: bottom(cabinets.row) - 23, depth: bottom(cabinets.row) });
  const rack = tilesOf("X").at(-1);
  if (rack) out.push({ art: "rack", x: rack.col * TILE, y: bottom(rack.row) - 34, depth: bottom(rack.row) });
  const coffee = tilesOf("t")[0];
  if (coffee) out.push({ art: "coffee-table", x: coffee.col * TILE + 1, y: coffee.row * TILE + 2, depth: bottom(coffee.row) });
  const board = tilesOf("V")[0];
  if (board) out.push({ art: "whiteboard", x: board.col * TILE, y: bottom(board.row) - 32, depth: bottom(board.row) });
  for (const t of tilesOf("a")) out.push({ art: "armchair", x: t.col * TILE, y: t.row * TILE, depth: t.row * TILE + 6 });
  for (const t of tilesOf("n")) out.push({ art: "side-table", x: t.col * TILE, y: bottom(t.row) - 15, depth: bottom(t.row) });
  for (const t of tilesOf("L")) out.push({ art: "lamp", x: t.col * TILE + 2, y: bottom(t.row) - 31, depth: bottom(t.row) });
  return out;
}

/** The server's lights: positions in the world (they blink at their own pace). */
export function rackLights(): { x: number; y: number; color: number }[] {
  const rack = tilesOf("X").at(-1);
  if (!rack) return [];
  const x0 = rack.col * TILE;
  const y0 = bottom(rack.row) - 34;
  const colors = [0x5bbf4a, 0x6ec3f5, 0xf0b43c, 0x5bbf4a];
  const out: { x: number; y: number; color: number }[] = [];
  for (let y = 4, i = 0; y < 30; y += 5, i++) {
    out.push({ x: x0 + 10, y: y0 + y, color: colors[i % colors.length]! });
    out.push({ x: x0 + 12, y: y0 + y, color: colors[(i + 1) % colors.length]! });
  }
  return out;
}

/** Above the coffee machine's spout (top-left of the steam). */
export function steamSpot(): { x: number; y: number } | null {
  const m = tilesOf("M")[0];
  return m ? { x: m.col * TILE + 5, y: bottom(m.row) - 33 - 8 } : null;
}

/** The lamp's light (centre). */
export function lampSpot(): { x: number; y: number } | null {
  const l = tilesOf("L")[0];
  return l ? { x: l.col * TILE + 8, y: bottom(l.row) - 26 } : null;
}
