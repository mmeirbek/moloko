/**
 * Bakes the office characters: 128×96 sheets (rows down/up/right × 8 frames: walk1-3,
 * type1-2, read1-2, seated — 16×32 each) from Pixel Agents' wardrobe (MIT; the art is based on
 * JIK-A-4's Metro City, CC0), with Pixel Agents' own renderer, into
 * apps/web/public/office/characters/char_NN.png.
 *
 * Runs in Docker, never on the host (it imports a checkout of pixel-agents):
 *
 *   docker run --rm -v <pixel-agents>:/pa:ro -v "$PWD":/w -w /tmp node:22.23.4-alpine sh -c \
 *     "npm i -s tsx@4 pngjs@7 >/dev/null && cp /w/infrastructure/scripts/office/bake-characters.mts . && \
 *      npx tsx bake-characters.mts /pa /w/apps/web/public/office/characters"
 *
 * The first six are Pixel Agents' default cast; the rest are new outfits from the same wardrobe.
 */
import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { pathToFileURL } from "node:url";

import { PNG } from "pngjs";

const [pa, out] = process.argv.slice(2);
if (!pa || !out) throw new Error("usage: bake-characters.mts <pixel-agents> <out dir>");
const art = join(pa, "webview-ui/src/characters/art");
const load = (p: string) => import(pathToFileURL(join(pa, p)).href);

const { decodeWardrobe, parseWardrobeManifest } = await load("webview-ui/src/characters/wardrobe.ts");
const { EYE_FOLDERS } = await load("webview-ui/src/characters/slots.ts");
const { CharacterRenderer } = await load("webview-ui/src/characters/renderer.ts");
const { DEFAULT_CHARACTER_PROFILES } = await load("core/src/defaultCharacterProfiles.ts");
const { CHARACTER_PROFILE_VERSION } = await load("core/src/characterProfiles.ts");

function pngs(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return pngs(path);
    return name.endsWith(".png") ? [path] : [];
  });
}

const files = new Map(
  pngs(art).map((path) => {
    const img = PNG.sync.read(readFileSync(path));
    const key = relative(art, path).replace(/\.png$/, "");
    return [key, { width: img.width, height: img.height, data: new Uint8ClampedArray(img.data) }] as const;
  }),
);
const manifest = parseWardrobeManifest(JSON.parse(readFileSync(join(art, "wardrobe.json"), "utf8")));
const renderer = new CharacterRenderer(decodeWardrobe(manifest, files, EYE_FOLDERS));

const tint = (h: number, s: number, b: number, c: number) => ({ h, s, b, c, colorize: true });
const swatch = (palette: string) => ({ h: 0, s: 0, b: 0, c: 0, palette });
const hair = {
  black: tint(9, 5, -72, -79),
  brown: tint(29, 42, -18, 6),
  ginger: tint(18, 70, 0, 10),
  blond: tint(42, 60, 30, 0),
  grey: tint(0, 0, 40, -30),
};
const MORE = [
  { name: "Hoodie", body: "flat", eyeShape: "plain", under: "basic", hair: "short", top: "turtleneck", pants: "jeans", shoes: "sneakers",
    colors: { top: tint(150, 40, -10, 0), hair: hair.ginger, pants: tint(220, 35, -30, -10), shoes: swatch("White"), skin: swatch("Pale") } },
  { name: "Glasses", body: "bust", eyeShape: "lashes", utop: "basic", under: "basic", hair: "high_ponytail", top: "tshirt", pants: "skirt", shades: "glasses",
    colors: { top: tint(265, 45, -5, 0), hair: hair.black, pants: tint(220, 20, -55, -30), skin: swatch("Dark") } },
  { name: "Beard", body: "flat", eyeShape: "plain", under: "basic", hair: "slicked_back", beard: "full_beard", top: "long_sleeved_shirt", jacket: "bomber", pants: "jeans", shoes: "boots",
    colors: { top: tint(0, 0, 60, 0), jacket: tint(95, 30, -35, 0), hair: hair.brown, pants: tint(215, 30, -45, -20), shoes: swatch("Black"), skin: swatch("Tan") } },
  { name: "Blonde", body: "bust", eyeShape: "lashes", utop: "basic", under: "basic", hair: "long_waves", full: "fitted_dress",
    colors: { full: tint(195, 55, 0, 0), hair: hair.blond, skin: swatch("Pale") } },
  { name: "Cap", body: "flat", eyeShape: "plain", under: "basic", hair: "short", hat: "plain_cap", top: "tank_top", pants: "shorts", shoes: "sneakers",
    colors: { top: tint(45, 80, 10, 0), hat: tint(5, 70, -15, 0), hair: hair.black, pants: tint(210, 25, -20, 0), shoes: swatch("White"), skin: swatch("Dark") } },
  { name: "Elder", body: "flat", eyeShape: "plain", under: "basic", hair: "side_swept", beard: "moustache", full: "suit_and_tie",
    colors: { full: tint(30, 25, -40, -10), hair: hair.grey } },
].map((p, i) => ({ id: `moloko-${i}`, ...p, v: CHARACTER_PROFILE_VERSION }));

const cast = [...DEFAULT_CHARACTER_PROFILES, ...MORE];
cast.forEach((profile, i) => {
  const sheet: Uint8ClampedArray = renderer.sheet(profile);
  const png = new PNG({ width: 128, height: 96 });
  png.data = Buffer.from(sheet);
  const file = join(out, `char_${String(i).padStart(2, "0")}.png`);
  writeFileSync(file, PNG.sync.write(png));
  console.log(file, profile.name);
});
