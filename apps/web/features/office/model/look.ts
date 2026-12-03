/** Which of the baked characters an agent is: the same one everywhere, from its id alone. Pure. */

/** Character sheets in public/office/characters (char_00 … char_11). */
export const CHARACTER_COUNT = 12;

/** FNV-1a, 32 bit. */
export function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function variantOf(agentId: string): number {
  return hash(agentId) % CHARACTER_COUNT;
}

export function sheetUrl(variant: number): string {
  return `/office/characters/char_${String(variant).padStart(2, "0")}.png`;
}

/** A small seeded random generator (mulberry32): idle wandering is varied but repeatable in tests. */
export function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
