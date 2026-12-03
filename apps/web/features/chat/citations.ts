/**
 * [n] in an answer → a link to source n in «Что я использовал» (#47). Only an exact `[digits]`
 * token that names a source this answer really had becomes a link; code, links and anything
 * else stay as written. Pure: tested.
 */

export type Piece = string | { cite: number };

// Not after a letter or digit, so `items[1]` in prose stays text; "[1][2]" are two citations.
const TOKEN = /(?<![\p{L}\p{N}_])\[(\d{1,3})\]/gu;

export function splitCitations(text: string, known: ReadonlySet<number>): Piece[] {
  const pieces: Piece[] = [];
  let last = 0;
  for (const match of text.matchAll(TOKEN)) {
    const n = Number(match[1]);
    if (!known.has(n)) continue;
    const at = match.index ?? 0;
    if (at > last) pieces.push(text.slice(last, at));
    pieces.push({ cite: n });
    last = at + match[0].length;
  }
  if (last < text.length) pieces.push(text.slice(last));
  return pieces;
}

/** The smallest slice of mdast this plugin needs. */
export interface MdNode {
  type: string;
  value?: string;
  children?: MdNode[];
  data?: { hName?: string; hProperties?: Record<string, unknown> };
}

// Inside these a [n] is not a citation (code, a link's own text, raw HTML that is not rendered).
const SKIP = new Set(["code", "inlineCode", "link", "linkReference", "definition", "html"]);

/** remark plugin: text nodes' [n] → `<sup data-cite="n">` elements (rendered by MarkdownBody). */
export function remarkCitations(known: ReadonlySet<number>) {
  return () => (tree: MdNode) => {
    if (known.size > 0) visit(tree, known);
  };
}

function visit(node: MdNode, known: ReadonlySet<number>): void {
  if (!node.children || SKIP.has(node.type)) return;
  const out: MdNode[] = [];
  for (const child of node.children) {
    if (child.type !== "text" || child.value === undefined) {
      visit(child, known);
      out.push(child);
      continue;
    }
    for (const piece of splitCitations(child.value, known)) {
      out.push(
        typeof piece === "string"
          ? { type: "text", value: piece }
          : {
              type: "citation",
              data: { hName: "sup", hProperties: { dataCite: piece.cite } },
              children: [{ type: "text", value: String(piece.cite) }],
            },
      );
    }
  }
  node.children = out;
}
