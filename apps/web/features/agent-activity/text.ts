/**
 * Untrusted model text → a few words of plain text, and a task's progress. Pure: tested. The
 * agents panel shows what each agent is doing with these.
 *
 * The latest message is untrusted model text: it is reduced to a few words of plain text
 * here (no markup, links, control or direction-override characters) before anything shows it.
 */

/** Words and letters of the activity label. */
export const ACTIVITY_WORDS = 4;
export const ACTIVITY_CHARS = 24;
/** The parts of a task this needs (structural, so the generated API types fit). */
export interface ProgressTask {
  status: string;
  progress: number;
}

const TERMINAL_TASK = new Set(["completed", "failed", "cancelled"]);

const DIRECTION_AND_INVISIBLE = /[\u0000-\u001f\u007f-\u009f­؜​-‏‪-‮⁠-⁩﻿]/g;
const PICTOGRAPHS = /[\p{Extended_Pictographic}\u{1f3fb}-\u{1f3ff}\u{fe0e}\u{fe0f}\u{20e3}]/gu;

/**
 * A few words of plain text from untrusted model text (or a task title): the first line /
 * sentence, without HTML, Markdown, links, emoji, control or bidi characters. null if
 * nothing readable is left.
 */
export function cleanActivity(
  text: unknown,
  { words = ACTIVITY_WORDS, chars = ACTIVITY_CHARS }: { words?: number; chars?: number } = {},
): string | null {
  if (typeof text !== "string") return null;
  let s = text.slice(0, 2000);
  s = s.replace(/```[\s\S]*?(```|$)/g, " "); // code blocks say nothing short
  s = s.replace(/<(script|style)\b[^>]*>[\s\S]*?(<\/\1\s*>|$)/gi, " "); // with their contents
  s = s.replace(/<\/?[a-z!?][^>]*>/gi, " "); // other HTML tags (a stray "<" goes below)
  s = s.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1"); // [text](url) → text
  s = s.replace(/\b(?:https?|ftp|file|data|javascript):\S*/gi, " ");
  s = s.replace(/&(?:[a-z]+|#\d+|#x[0-9a-f]+);/gi, " "); // HTML entities
  s = s.replace(DIRECTION_AND_INVISIBLE, (ch) => (ch === "\n" ? "\n" : " "));
  s = s.replace(PICTOGRAPHS, " ");
  s = s.replace(/[*`#>|~\\{}[\]<]/g, " ");
  s = s.replace(/(^|\s)_+|_+(?=\s|$)/g, "$1");
  const line = s
    .split("\n")
    .map((l) => l.replace(/^\s*(?:[-+•·]|\d+[.)])\s+/, "").trim())
    .find((l) => /[\p{L}\p{N}]/u.test(l));
  if (!line) return null;
  // the first sentence, if the line goes on
  const sentence = line.split(/(?<=[.!?…])\s+/)[0]!.replace(/\s+/g, " ").trim();
  const all = sentence.split(" ").filter((w) => /[\p{L}\p{N}]/u.test(w));
  let out = all.slice(0, Math.max(1, words)).join(" ");
  let cut = all.length > words;
  if (out.length > chars) {
    out = out.slice(0, chars - 1);
    const space = out.lastIndexOf(" ");
    if (space > chars / 2) out = out.slice(0, space);
    cut = true;
  }
  // a cut ends in "…"; a whole one keeps "!" or "?" but not a trailing full stop or comma
  out = out.replace(cut ? /[\s,.:;!?…–—-]+$/u : /[\s,.:;–—-]+$/u, "");
  if (!/[\p{L}\p{N}]/u.test(out)) return null;
  return cut ? `${out}…` : out;
}

/**
 * The task's progress in % when it is known: from its subtasks (done / all — the same rule
 * as the server's scheduler, which updates the parent without an event of its own) or from
 * the task's own `progress` when that is above 0. null = unknown.
 */
export function taskPercent(task: ProgressTask, children: ProgressTask[]): number | null {
  const own = Number.isFinite(task.progress) ? task.progress : 0;
  const max = task.status === "completed" ? 100 : 99;
  if (children.length > 0) {
    const done = children.filter((c) => TERMINAL_TASK.has(c.status)).length;
    const fromChildren = Math.floor((done * 100) / children.length);
    return Math.max(0, Math.min(max, Math.max(own, fromChildren)));
  }
  if (own > 0) return Math.min(max, Math.round(own));
  return null;
}
