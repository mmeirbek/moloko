/**
 * The chat's widgets (apps/api/app/services/chat_format.py tells the model about them): a
 * callout box from a GitHub alert (`> [!NOTE]`), a row of number cards from a ```stats block,
 * and a ```mermaid diagram once its fence is closed. Model output is untrusted: anything that
 * does not parse stays ordinary Markdown. Pure: tested.
 */

import type { MdNode } from "./citations";

export type CalloutKind = "note" | "tip" | "warning" | "caution";

// GitHub's five alerts; IMPORTANT reads like a warning here («Важно»).
const ALERTS: Record<string, CalloutKind> = {
  note: "note",
  tip: "tip",
  important: "warning",
  warning: "warning",
  caution: "caution",
};
const MARKER = /^\[!(note|tip|important|warning|caution)\][ \t]*(?:\n|$)/i;

/** remark plugin: a blockquote opening with `[!NOTE]` (…) becomes a callout — the marker is
 *  dropped and the quote carries `data-callout` (only this plugin can set it: raw HTML in
 *  model output is not rendered). */
export function remarkCallouts() {
  return (tree: MdNode) => visit(tree);
}

function visit(node: MdNode): void {
  for (const child of node.children ?? []) {
    if (child.type === "blockquote") callout(child);
    visit(child);
  }
}

function callout(quote: MdNode): void {
  const first = quote.children?.[0];
  const text = first?.type === "paragraph" ? first.children?.[0] : undefined;
  const match = text?.type === "text" ? MARKER.exec(text.value ?? "") : null;
  const kind = match ? ALERTS[(match[1] ?? "").toLowerCase()] : undefined;
  if (!first || !text || !match || !kind) return;
  text.value = (text.value ?? "").slice(match[0].length);
  if (text.value === "") first.children = first.children?.slice(1);
  if (first.children?.length === 0) quote.children = quote.children?.slice(1);
  quote.data = { ...quote.data, hProperties: { ...quote.data?.hProperties, dataCallout: kind } };
}

export function isCallout(value: unknown): value is CalloutKind {
  return value === "note" || value === "tip" || value === "warning" || value === "caution";
}

export interface Stat {
  value: string;
  label: string;
}

const MAX_STATS = 8;
const MAX_VALUE = 24;
const MAX_LABEL = 80;

function clip(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

/** A ```stats block: one `value | label` per line, 1–8 lines. Null when any line is not one
 *  (the block then stays code). */
export function parseStats(code: string): Stat[] | null {
  const lines = code
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length === 0 || lines.length > MAX_STATS) return null;
  const stats: Stat[] = [];
  for (const line of lines) {
    const cut = line.indexOf("|");
    if (cut < 0) return null;
    const value = line.slice(0, cut).trim();
    const label = line.slice(cut + 1).trim();
    if (!value || !label) return null;
    stats.push({ value: clip(value, MAX_VALUE), label: clip(label, MAX_LABEL) });
  }
  return stats;
}

/** Whether the fenced block at [start, end) of the Markdown source has its closing fence:
 *  while an answer streams, an open ```mermaid block is still being written. */
export function fenceClosed(source: string, start: number | undefined, end: number | undefined): boolean {
  if (start === undefined || end === undefined) return false;
  const block = source.slice(start, end);
  const fence = /^[ \t]*(`{3,}|~{3,})/.exec(block)?.[1];
  const lines = block.trimEnd().split("\n");
  const last = lines.length > 1 ? (lines[lines.length - 1] ?? "").trim() : "";
  return !!fence && last.length >= fence.length && [...last].every((c) => c === fence[0]);
}
