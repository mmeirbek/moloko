/**
 * Name tags over the map without overlaps (Cubicle shrinks and hides them on phones): the most
 * important ones first — the selected agent, who waits for the owner, who works — and a tag that
 * would cover one already placed is left out (the list under the map still names everyone). Pure.
 */
export interface LabelIn {
  id: string;
  /** centre x and top y in CSS px */
  x: number;
  y: number;
  w: number;
  h: number;
  /** lower goes first */
  priority: number;
}

const GAP = 2;

/** Rough width of a tag in CSS px (11 px font plus padding). */
export function labelWidth(text: string, maxChars = 12): number {
  return Math.min(text.length, maxChars + 1) * 6.4 + 12;
}

export function placeLabels(items: LabelIn[], width: number): Map<string, number> {
  const placed: { l: number; t: number; r: number; b: number }[] = [];
  const shown = new Map<string, number>();
  const order = [...items].sort((a, b) => a.priority - b.priority || a.y - b.y || a.x - b.x);
  for (const it of order) {
    const half = it.w / 2;
    const x = Math.max(half, Math.min(width - half, it.x)); // keep inside the map
    const rect = { l: x - half, t: it.y, r: x + half, b: it.y + it.h };
    const hit = placed.some((p) => rect.l < p.r + GAP && rect.r + GAP > p.l && rect.t < p.b + GAP && rect.b + GAP > p.t);
    if (hit) continue;
    placed.push(rect);
    shown.set(it.id, x);
  }
  return shown;
}
