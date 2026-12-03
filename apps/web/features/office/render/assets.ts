/**
 * Loads the office art (public/office, from Pixel Agents — see public/office/CREDITS.md) and
 * prepares the themed pieces: floors and walls recoloured for the light or dark theme, and a
 * white silhouette of every character sheet for the selection outline.
 */
import { SPRITES, type SpriteName } from "../model/layout";
import { CHARACTER_COUNT, sheetUrl } from "../model/look";
import { colorizePixels, type Hsbc } from "./colorize";

export type Theme = "light" | "dark";

/** Floors: 'w' wood, 'c' lounge, 'k' checkered; and the walls. Dark is Pixel Agents' own office. */
export const PALETTES: Record<Theme, Record<"w" | "c" | "k" | "wall", Hsbc>> = {
  dark: {
    w: { h: 25, s: 48, b: -43, c: -88 },
    c: { h: 209, s: 39, b: -25, c: -80 },
    k: { h: 209, s: 0, b: -16, c: -8 },
    wall: { h: 214, s: 30, b: -100, c: -55 },
  },
  light: {
    w: { h: 30, s: 52, b: -18, c: -86 },
    c: { h: 200, s: 42, b: 12, c: -82 },
    k: { h: 30, s: 8, b: 6, c: -20 },
    wall: { h: 32, s: 28, b: 8, c: -45 },
  },
};

const FLOOR_FILE = { w: "floor_6", c: "floor_0", k: "floor_8" } as const;

export interface Art {
  furniture: Record<SpriteName, HTMLImageElement>;
  characters: HTMLImageElement[];
  /** white silhouettes of the sheets (selection outline) */
  outlines: HTMLCanvasElement[];
  floorGray: Record<"w" | "c" | "k", HTMLImageElement>;
  wallGray: HTMLImageElement;
}

export interface Themed {
  floors: Record<"w" | "c" | "k", HTMLCanvasElement>;
  /** 16 wall pieces (16×32) by neighbour mask N=1 E=2 S=4 W=8 */
  walls: HTMLCanvasElement[];
}

function image(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`office art: ${src}`));
    img.src = src;
  });
}

function canvas(w: number, h: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return [c, c.getContext("2d", { willReadFrequently: true })!];
}

function silhouette(img: HTMLImageElement): HTMLCanvasElement {
  const [c, ctx] = canvas(img.width, img.height);
  ctx.drawImage(img, 0, 0);
  ctx.globalCompositeOperation = "source-in";
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, c.width, c.height);
  return c;
}

let loading: Promise<Art> | null = null;

export function loadArt(): Promise<Art> {
  loading ??= (async () => {
    const names = Object.keys(SPRITES) as SpriteName[];
    const [furniture, characters, floors, wallGray] = await Promise.all([
      Promise.all(names.map((n) => image(`/office/furniture/${n}.png`))),
      Promise.all(Array.from({ length: CHARACTER_COUNT }, (_, i) => image(sheetUrl(i)))),
      Promise.all((["w", "c", "k"] as const).map((k) => image(`/office/tiles/${FLOOR_FILE[k]}.png`))),
      image("/office/tiles/wall_0.png"),
    ]);
    return {
      furniture: Object.fromEntries(names.map((n, i) => [n, furniture[i]!])) as Record<SpriteName, HTMLImageElement>,
      characters,
      outlines: characters.map(silhouette),
      floorGray: { w: floors[0]!, c: floors[1]!, k: floors[2]! },
      wallGray,
    };
  })();
  loading.catch(() => {
    loading = null; // try again next time
  });
  return loading;
}

function colorized(img: CanvasImageSource, sx: number, sy: number, w: number, h: number, color: Hsbc): HTMLCanvasElement {
  const [c, ctx] = canvas(w, h);
  ctx.drawImage(img, sx, sy, w, h, 0, 0, w, h);
  const data = ctx.getImageData(0, 0, w, h);
  colorizePixels(data.data, color);
  ctx.putImageData(data, 0, 0);
  return c;
}

const themedCache = new Map<Theme, Themed>();

export function themed(art: Art, theme: Theme): Themed {
  const hit = themedCache.get(theme);
  if (hit) return hit;
  const p = PALETTES[theme];
  const floors = {
    w: colorized(art.floorGray.w, 0, 0, 16, 16, p.w),
    c: colorized(art.floorGray.c, 0, 0, 16, 16, p.c),
    k: colorized(art.floorGray.k, 0, 0, 16, 16, p.k),
  };
  const walls = Array.from({ length: 16 }, (_, mask) =>
    colorized(art.wallGray, (mask % 4) * 16, Math.floor(mask / 4) * 32, 16, 32, p.wall),
  );
  const out = { floors, walls };
  themedCache.set(theme, out);
  return out;
}
