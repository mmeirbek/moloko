/**
 * Which name tags and captions the office shows. Most important first; one that would overlap an
 * earlier one is skipped. The selected and the hovered agent always show both; "waiting for
 * approval" captions come next and show at any zoom; names need the office at 100 % or more
 * (smaller, a 12 px tag is as tall as a character). What the others are doing stays in their
 * progress bars: a caption over every desk turned the office into a table.
 * Pure: tested. The scene measures the text and applies the answer.
 */
export interface Box {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface LabelItem {
  box: Box;
  kind: "name" | "caption" | "approval";
  /** selected or hovered: always shown */
  forced: boolean;
  rank: number;
  /** the character's y, for a stable order between equal ranks */
  y: number;
}

export function visibleLabels(items: LabelItem[], opts: { all: boolean }): Set<LabelItem> {
  const order = [...items].sort((a, b) => b.rank - a.rank || a.y - b.y);
  const placed: Box[] = [];
  const shown = new Set<LabelItem>();
  for (const item of order) {
    const { box } = item;
    const free = placed.every((p) => box.x2 <= p.x1 || box.x1 >= p.x2 || box.y2 <= p.y1 || box.y1 >= p.y2);
    const allowed = item.kind === "approval" || (opts.all && item.kind === "name");
    if (item.forced || (free && allowed)) {
      shown.add(item);
      placed.push(box);
    }
  }
  return shown;
}
