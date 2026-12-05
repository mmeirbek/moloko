/*
 * Voice mode (Sprint 21): a streamed markdown answer → sentences worth speaking, as soon as
 * each one is complete, so the first words are spoken while the rest is still being written.
 *
 * A sentence ends at . ! ? … followed by a space and a word that does not start in lower case,
 * or at a line break. Not an end: abbreviations (т. е., г., e.g., Mr.), initials, numbers
 * (3.14), list markers (1.). Code blocks are not read: one short note («код — на экране») stands
 * for each. Markdown marks, links and emoji are removed. A sentence that runs too long is cut at
 * a comma or a space. The first words go out at the first clause — a comma after a few words,
 * else a space after about 40 characters — so the voice starts before the sentence is written.
 */

const ABBREVIATIONS = new Set([
  // ru
  "т.е", "т.к", "т.д", "т.п", "т.н", "др", "пр", "г", "гг", "в", "вв", "ул", "им", "напр", "см", "стр", "руб",
  "тыс", "млн", "млрд", "коп", "мин", "сек", "ср", "проф", "акад", "доц", "рис", "табл", "англ", "рус", "лат",
  // en
  "e.g", "i.e", "vs", "mr", "mrs", "ms", "dr", "prof", "st", "jr", "sr", "inc", "ltd", "co", "no", "fig",
  "approx", "u.s", "a.m", "p.m",
]);

const END = /[.!?…]/;
const CLOSERS = /["'»”’)\]]/;
const EMOJI = /\p{Extended_Pictographic}(\u{FE0F}|\u{200D}\p{Extended_Pictographic})*/gu;
const FENCE = "```";

export type SplitterOptions = {
  /** Spoken instead of a code block. */
  codeNote?: string;
  /** Cut the first sentence at a space after this many characters (fast start). */
  firstMax?: number;
  /** …or at its first comma (; : —) after this many. */
  firstClause?: number;
  /** …and every later one after this many. */
  max?: number;
};

/** Markdown of one sentence → plain text to read (empty when nothing is worth saying). */
export function speakable(text: string): string {
  const plain = text
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ") // images
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1") // links → their text
    .replace(/`([^`]*)`/g, "$1") // inline code → its text
    .replace(/^\s*(#{1,6}|>|[-*+•]|\d+[.)])\s+/gm, "") // headings, quotes, list markers
    .replace(/\[\d+\]/g, "") // citation marks [1]
    .replace(/[*_~|]+/g, " ") // emphasis, tables
    .replace(EMOJI, " ")
    .replace(/\s+/g, " ")
    .trim();
  return /[\p{L}\p{N}]/u.test(plain) ? plain : "";
}

/** The word right before index `dot` (the dot itself excluded), lower case. */
function wordBefore(text: string, dot: number): string {
  let start = dot;
  while (start > 0 && !/\s/.test(text[start - 1]!)) start--;
  return text.slice(start, dot).replace(/^["'«“(\[]+/, "").toLowerCase();
}

/** Is the "." at `i` the end of a sentence, given the next word starts with `next`? */
function endsSentence(text: string, i: number, next: string): boolean {
  if (text[i] !== ".") return !/\p{Ll}/u.test(next); // ! ? …
  if (text[i - 1] === ".") return !/\p{Ll}/u.test(next); // "..."
  const word = wordBefore(text, i);
  if (/^\d+$/.test(word)) {
    // "1. Пункт" at a line start is a list marker; "в 2024. Потом" ends a sentence.
    const lineStart = text.lastIndexOf("\n", i) + 1;
    if (text.slice(lineStart, i).trim() === word) return false;
  }
  if (ABBREVIATIONS.has(word)) return false;
  if (/^\p{L}$/u.test(word)) return false; // initials: А. С. Пушкин, J. R. R. Tolkien
  return !/\p{Ll}/u.test(next);
}

/**
 * Feed answer text as it streams (`push`), take finished sentences; `flush` at the end gives the
 * rest. Pure and synchronous: easy to test, nothing to cancel.
 */
export class SentenceSplitter {
  private buffer = "";
  private inCode = false;
  private emitted = 0;
  private readonly codeNote: string;
  private readonly firstMax: number;
  private readonly firstClause: number;
  private readonly max: number;

  constructor(options: SplitterOptions = {}) {
    this.codeNote = options.codeNote ?? "";
    this.firstMax = options.firstMax ?? 40;
    this.firstClause = options.firstClause ?? 12;
    this.max = options.max ?? 220;
  }

  /** Characters received and not yet said (where the next sentence starts, from the end). */
  get pending(): number {
    return this.buffer.length;
  }

  push(delta: string): string[] {
    this.buffer += delta;
    const out: string[] = [];
    this.drain(out, false);
    return out;
  }

  flush(): string[] {
    const out: string[] = [];
    this.drain(out, true);
    if (!this.inCode) this.emit(out, speakable(this.buffer));
    this.buffer = "";
    this.inCode = false;
    return out;
  }

  private emit(out: string[], sentence: string) {
    if (!sentence) return;
    out.push(sentence);
    this.emitted++;
  }

  private drain(out: string[], final: boolean) {
    for (;;) {
      // Code fences: everything between them is skipped, the note is said once.
      const fence = this.buffer.indexOf(FENCE);
      if (this.inCode) {
        if (fence < 0) {
          // Keep a possible half-typed closing fence, drop the rest of the code.
          this.buffer = this.buffer.slice(Math.max(0, this.buffer.length - 2));
          return;
        }
        this.buffer = this.buffer.slice(fence + FENCE.length);
        this.inCode = false;
        continue;
      }
      const cut = this.findEnd(fence < 0 ? this.buffer.length : fence, final);
      if (cut > 0) {
        this.emit(out, speakable(this.buffer.slice(0, cut)));
        this.buffer = this.buffer.slice(cut);
        continue;
      }
      if (fence < 0) return;
      this.emit(out, speakable(this.buffer.slice(0, fence)));
      this.emit(out, this.codeNote);
      this.buffer = this.buffer.slice(fence + FENCE.length);
      this.inCode = true;
    }
  }

  /** Length of the first complete sentence within `limit`, or 0 when there is none yet. */
  private findEnd(limit: number, final: boolean): number {
    const text = this.buffer;
    for (let i = 0; i < limit; i++) {
      const c = text[i]!;
      if (c === "\n") {
        if (speakable(text.slice(0, i))) return i + 1;
        continue;
      }
      if (!END.test(c)) continue;
      let j = i + 1;
      while (j < limit && (END.test(text[j]!) || CLOSERS.test(text[j]!))) j++;
      if (j >= limit) {
        if (final || limit < text.length) return endsSentence(text, i, "") ? j : 0;
        return 0; // wait: the next characters decide
      }
      if (!/\s/.test(text[j]!)) continue; // 3.14, example.com
      let k = j;
      while (k < limit && /[ \t]/.test(text[k]!)) k++;
      if (k >= limit && !final && limit === text.length) return 0; // the next word is not here yet
      if (text[k] === "\n" || endsSentence(text, i, text[k] ?? "")) return j;
      i = j - 1;
    }
    if (this.emitted === 0) {
      const clause = /(?:[,;:]|\s—)\s/gu;
      clause.lastIndex = this.firstClause;
      const at = clause.exec(text.slice(0, limit));
      if (at) return at.index + at[0].trimEnd().length;
    }
    // Too long without an end: cut at the last comma, else the last space.
    const max = this.emitted === 0 ? this.firstMax : this.max;
    if (limit > max) {
      const head = text.slice(0, limit);
      const comma = Math.max(head.lastIndexOf(", "), head.lastIndexOf("; "), head.lastIndexOf(": "), head.lastIndexOf(" — "));
      if (comma > max / 3) return comma + 1;
      const space = head.lastIndexOf(" ", max);
      if (space > max / 3) return space;
    }
    return 0;
  }
}
