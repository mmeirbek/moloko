/**
 * Draws one frame of the office on a Canvas 2D, the way Pixel Agents does: the floor first, then
 * walls, furniture and characters sorted by their bottom edge, then bubbles and confetti on top.
 * World units are art pixels; the context is already scaled to whole device pixels per art pixel.
 */
import { characterZ, pieceZ, SPRITES, TILE, type Layout, type Piece } from "../model/layout";
import { hash, seeded } from "../model/look";
import { frameOf, isSeated, SITTING_OFFSET, type Char, type Effect, type OfficeSim } from "../model/sim";
import type { Bubble } from "../model/state";
import type { Art, Theme, Themed } from "./assets";

const FRAME_W = 16;
const FRAME_H = 32;
const DIR_ROW = { down: 0, up: 1, right: 2, left: 2 } as const;
const PC_ON = ["PC_FRONT_ON_1", "PC_FRONT_ON_2", "PC_FRONT_ON_3"] as const;

export interface Scene {
  ctx: CanvasRenderingContext2D;
  art: Art;
  tiles: Themed;
  theme: Theme;
  sim: OfficeSim;
  /** seconds since start */
  t: number;
  selected: string | null;
}

const floorCache = new WeakMap<Themed, Map<string, HTMLCanvasElement>>();

function floorOf(layout: Layout, tiles: Themed): HTMLCanvasElement {
  let byLayout = floorCache.get(tiles);
  if (!byLayout) floorCache.set(tiles, (byLayout = new Map()));
  const hit = byLayout.get(layout.name);
  if (hit) return hit;
  const c = document.createElement("canvas");
  c.width = layout.cols * TILE;
  c.height = layout.rows * TILE;
  const ctx = c.getContext("2d")!;
  layout.tiles.forEach((line, row) =>
    [...line].forEach((t, col) => {
      if (t === "w" || t === "c" || t === "k") ctx.drawImage(tiles.floors[t], col * TILE, row * TILE);
    }),
  );
  byLayout.set(layout.name, c);
  return c;
}

interface Drawable {
  z: number;
  draw: () => void;
}

/** The neighbour mask of a wall tile (N=1 E=2 S=4 W=8; outside the map is not a wall). */
export function wallMask(tiles: string[], col: number, row: number): number {
  const wall = (c: number, r: number) => tiles[r]?.[c] === "#";
  return (wall(col, row - 1) ? 1 : 0) | (wall(col + 1, row) ? 2 : 0) | (wall(col, row + 1) ? 4 : 0) | (wall(col - 1, row) ? 8 : 0);
}

export function drawScene(s: Scene): void {
  const { ctx, art, tiles, sim, t } = s;
  const layout = sim.layout;
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, layout.cols * TILE, layout.rows * TILE);
  ctx.drawImage(floorOf(layout, tiles), 0, 0);

  const list: Drawable[] = [];
  layout.tiles.forEach((line, row) =>
    [...line].forEach((ch, col) => {
      if (ch !== "#") return;
      const piece = tiles.walls[wallMask(layout.tiles, col, row)]!;
      list.push({ z: (row + 1) * TILE - 0.01, draw: () => ctx.drawImage(piece, col * TILE, row * TILE + TILE - FRAME_H) });
    }),
  );

  const screens = screensOn(sim);
  for (const p of layout.pieces) list.push({ z: pieceZ(p, layout), draw: () => drawPiece(ctx, art, p, screens, t) });
  for (const c of sim.chars.values()) list.push({ z: characterZ(c.y), draw: () => drawCharacter(ctx, art, c, s.selected === c.id) });

  list.sort((a, b) => a.z - b.z);
  for (const d of list) d.draw();

  if (s.theme === "dark") glow(ctx, layout, screens, t);
  for (const c of sim.chars.values()) {
    const bubble = c.behaviour.bubble;
    if (bubble && c.path.length === 0) drawBubble(ctx, bubble, c, t);
  }
  for (const e of sim.effects) drawConfetti(ctx, e);
}

/** Which desks have their screen on: the desk's agent is sitting there and working. */
function screensOn(sim: OfficeSim): Set<number> {
  const on = new Set<number>();
  for (const c of sim.chars.values()) {
    const desk = sim.deskOf(c.id);
    if (desk === undefined || !c.behaviour.screen || c.behaviour.place !== "desk") continue;
    const seat = sim.layout.desks[desk];
    if (seat && c.col === seat.col && c.row === seat.row && c.path.length === 0) on.add(desk);
  }
  return on;
}

function drawPiece(ctx: CanvasRenderingContext2D, art: Art, p: Piece, screens: Set<number>, t: number): void {
  let name = p.sprite;
  if (p.pc !== undefined) name = screens.has(p.pc) ? PC_ON[Math.floor(t * 4 + p.pc) % 3]! : "PC_FRONT_OFF";
  else if (name.startsWith("PC_FRONT_ON")) name = PC_ON[Math.floor(t * 2) % 3]!; // the owner's computer is always on
  const img = art.furniture[name];
  const info = SPRITES[p.sprite];
  const x = p.col * TILE;
  const y = p.row * TILE + info.h * TILE - img.height;
  if (p.mirror) {
    ctx.save();
    ctx.translate(x + img.width, y);
    ctx.scale(-1, 1);
    ctx.drawImage(img, 0, 0);
    ctx.restore();
  } else ctx.drawImage(img, x, y);
}

/** Where a character's sprite starts (top-left), in whole art pixels. */
export function spriteOrigin(c: Pick<Char, "x" | "y" | "pose" | "hop">): { x: number; y: number } {
  const lift = c.hop > 0 ? Math.round(Math.sin((c.hop / 0.35) * Math.PI) * 4) : 0;
  return {
    x: Math.round(c.x - FRAME_W / 2),
    y: Math.round(c.y + (isSeated(c.pose) ? SITTING_OFFSET : 0) - FRAME_H - lift),
  };
}

function drawCharacter(ctx: CanvasRenderingContext2D, art: Art, c: Char, selected: boolean): void {
  const frame = frameOf(c.pose, c.anim, c.behaviour.animated);
  const sx = frame * FRAME_W;
  const sy = DIR_ROW[c.dir] * FRAME_H;
  const { x, y } = spriteOrigin(c);
  const sheet = art.characters[c.variant]!;
  const blit = (img: CanvasImageSource, dx: number, dy: number) => {
    if (c.dir === "left") {
      ctx.save();
      ctx.translate(x + dx + FRAME_W, y + dy);
      ctx.scale(-1, 1);
      ctx.drawImage(img, sx, sy, FRAME_W, FRAME_H, 0, 0, FRAME_W, FRAME_H);
      ctx.restore();
    } else ctx.drawImage(img, sx, sy, FRAME_W, FRAME_H, x + dx, y + dy, FRAME_W, FRAME_H);
  };
  if (selected) {
    const outline = art.outlines[c.variant]!;
    for (const [dx, dy] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ] as const)
      blit(outline, dx, dy);
  }
  blit(sheet, 0, 0);
  if (c.pose === "raise") raisedHand(ctx, x, y, c.dir, skinOf(art, c.variant));
}

const skins = new Map<number, string>();

/** The face colour of a sheet (a cheek pixel of the front-facing standing frame). */
function skinOf(art: Art, variant: number): string {
  const hit = skins.get(variant);
  if (hit) return hit;
  const c = document.createElement("canvas");
  c.width = c.height = 1;
  const ctx = c.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(art.characters[variant]!, FRAME_W + 7, 13, 1, 1, 0, 0, 1, 1);
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  const hex = `rgb(${r},${g},${b})`;
  skins.set(variant, hex);
  return hex;
}

/** Cubicle's idea: an agent that needs the owner raises a hand. Drawn over the sprite. */
function raisedHand(ctx: CanvasRenderingContext2D, x: number, y: number, dir: Char["dir"], skin: string): void {
  const ax = dir === "left" ? x + 1 : x + 13; // the arm on the side away from the face's turn
  ctx.fillStyle = "#2a1f1d"; // outline
  ctx.fillRect(ax - 1, y + 2, 4, 5); // hand
  ctx.fillRect(ax, y + 6, 2, 13); // arm
  ctx.fillStyle = skin;
  ctx.fillRect(ax, y + 3, 2, 3);
  ctx.fillRect(ax + (dir === "left" ? 0 : 1), y + 7, 1, 11);
}

const BUBBLE_INK: Record<NonNullable<Bubble>, string> = {
  needs: "#d9480f",
  done: "#2f9e44",
  failed: "#e03131",
  pause: "#555566",
};

/** Pixel Agents' speech bubble (11×13: grey border, pale fill, a tail), with our sign inside. */
function drawBubble(ctx: CanvasRenderingContext2D, kind: NonNullable<Bubble>, c: Char, t: number): void {
  const { x, y } = spriteOrigin(c);
  const bob = kind === "needs" ? Math.round(Math.sin(t * 5 + c.x) * 1.5) : 0;
  const bx = x + 2;
  const by = y - 10 + bob + (isSeated(c.pose) ? 4 : 0);
  ctx.fillStyle = "#555566";
  ctx.fillRect(bx, by, 11, 10);
  ctx.fillRect(bx + 4, by + 10, 3, 1);
  ctx.fillRect(bx + 5, by + 11, 1, 1);
  ctx.fillStyle = "#eeeeff";
  ctx.fillRect(bx + 1, by + 1, 9, 8);
  ctx.fillRect(bx + 5, by + 9, 1, 1);
  ctx.fillStyle = BUBBLE_INK[kind];
  const px = (dx: number, dy: number, w = 1, h = 1) => ctx.fillRect(bx + dx, by + dy, w, h);
  switch (kind) {
    case "needs":
      px(5, 2, 1, 4);
      px(5, 7);
      break;
    case "done":
      px(3, 5);
      px(4, 6);
      px(5, 5);
      px(6, 4);
      px(7, 3);
      break;
    case "failed":
      for (let i = 0; i < 5; i++) {
        px(3 + i, 2 + i);
        px(7 - i, 2 + i);
      }
      break;
    case "pause":
      px(3, 2, 2, 5);
      px(6, 2, 2, 5);
      break;
  }
}

/** Night: the working screens cast a soft green light on their desks. */
function glow(ctx: CanvasRenderingContext2D, layout: Layout, screens: Set<number>, t: number): void {
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  for (const p of layout.pieces) {
    if (p.pc === undefined || !screens.has(p.pc)) continue;
    const cx = p.col * TILE + 8;
    const cy = p.row * TILE + 10;
    const g = ctx.createRadialGradient(cx, cy, 1, cx, cy, 22);
    const a = 0.16 + Math.sin(t * 3 + p.pc) * 0.02;
    g.addColorStop(0, `rgba(120,255,170,${a})`);
    g.addColorStop(1, "rgba(120,255,170,0)");
    ctx.fillStyle = g;
    ctx.fillRect(cx - 22, cy - 22, 44, 44);
  }
  ctx.restore();
}

const CONFETTI = ["#ff6b6b", "#ffd43b", "#69db7c", "#4dabf7", "#da77f2", "#ffa94d"];

function drawConfetti(ctx: CanvasRenderingContext2D, e: Effect): void {
  const rand = seeded(e.seed || hash("c"));
  const life = 1.6;
  ctx.save();
  ctx.globalAlpha = Math.max(0, 1 - e.t / life);
  for (let i = 0; i < 22; i++) {
    const angle = -Math.PI / 2 + (rand() - 0.5) * 2.2;
    const speed = 40 + rand() * 50;
    const x = e.x + Math.cos(angle) * speed * e.t;
    const y = e.y + Math.sin(angle) * speed * e.t + 90 * e.t * e.t;
    ctx.fillStyle = CONFETTI[i % CONFETTI.length]!;
    ctx.fillRect(Math.round(x), Math.round(y), rand() > 0.5 ? 2 : 1, 2);
  }
  ctx.restore();
}
