// Pure helpers of the day planner (#126). Days are "YYYY-MM-DD" strings and times are minutes
// from the owner's midnight, exactly as the server sends them: the browser's own time zone
// never enters (the owner's day is on the owner's clock, even on a laptop set to UTC).
import type { PlannerAgentRun, PlannerBlock, PlannerCategory } from "@moloko/shared-types";

export const DAY_MIN = 24 * 60;
export const STEP = 15;

export function hm(min: number): string {
  const m = Math.max(0, Math.min(DAY_MIN, Math.round(min)));
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

export function parseHm(value: string): number | null {
  const m = /^(\d{1,2})[:.](\d{2})$/.exec(value.trim());
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h < 24 && min < 60 ? h * 60 + min : null;
}

/** "1 h 30 min" parts, for the caller's translations. */
export function durationParts(min: number): { h: number; m: number } {
  return { h: Math.floor(min / 60), m: min % 60 };
}

export function snap(min: number, step = STEP): number {
  return Math.round(min / step) * step;
}

export function clampStart(start: number, duration: number): number {
  return Math.max(0, Math.min(DAY_MIN - duration, start));
}

const toDate = (day: string) => new Date(`${day}T00:00:00Z`);
export const isoDay = (d: Date) => d.toISOString().slice(0, 10);

export function addDays(day: string, n: number): string {
  const d = toDate(day);
  d.setUTCDate(d.getUTCDate() + n);
  return isoDay(d);
}

/** Monday of the day's week (weeks start on Monday, like the owner's calendar). */
export function weekStart(day: string): string {
  const wd = toDate(day).getUTCDay(); // 0 = Sunday
  return addDays(day, -((wd + 6) % 7));
}

/** 1 = Monday … 7 = Sunday (the API's weekdays). */
export function isoWeekday(day: string): number {
  return ((toDate(day).getUTCDay() + 6) % 7) + 1;
}

export function formatDay(day: string, locale: string, opts: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(locale, { ...opts, timeZone: "UTC" }).format(toDate(day));
}

// --- quick add: "18:00 спортзал 1ч", "7:30 run 45m", "шахматы 30 мин" ---------------------------

const WORDS: [PlannerCategory, RegExp][] = [
  ["sleep", /сон|спать|отбой|sleep|bed|nap/i],
  ["morning", /подъ[её]м|утр|зарядк|душ|wake|morning|shower/i],
  ["coding", /код|программ|кодинг|pr\b|code|coding|dev/i],
  ["chess", /шахмат|chess|lichess|задач[иа] по шахматам/i],
  ["tiktok", /tiktok|тикток|тик-ток|видео|ролик|reels|shorts|монтаж/i],
  ["sport", /спорт|зал|трениров|бег|пробежк|йог|плаван|gym|run|workout|yoga|swim/i],
  ["meal", /завтрак|обед|ужин|еда|перекус|breakfast|lunch|dinner|meal/i],
  ["rest", /отдых|прогулк|медитац|чтени|книг|rest|walk|read|meditat/i],
  ["social", /друз|семь|встреч|звонок|созвон|friends|family|call|meet/i],
  ["errand", /магазин|дела|покупк|уборк|errand|shop|clean|bank/i],
  ["focus", /фокус|учёб|учеб|работ|deep|focus|study|work/i],
];

export function guessCategory(title: string): PlannerCategory {
  return WORDS.find(([, re]) => re.test(title))?.[0] ?? "other";
}

export interface QuickAdd {
  title: string;
  start: number | null;
  duration: number;
  category: PlannerCategory;
}

export function parseQuickAdd(text: string): QuickAdd | null {
  let rest = ` ${text.trim()} `;
  let start: number | null = null;
  const time = /\s(?:в\s|at\s)?(\d{1,2})[:.](\d{2})\s/i.exec(rest);
  if (time && Number(time[1]) < 24 && Number(time[2]) < 60) {
    start = Number(time[1]) * 60 + Number(time[2]);
    rest = rest.replace(time[0], " ");
  }
  let duration = 60;
  const dur = /\s(\d+(?:[.,]\d+)?)\s?(ч|час(?:а|ов)?|h|hr|hours?|м|мин(?:ут[аы]?)?|m|min|minutes?)(?=\s)/i.exec(rest);
  if (dur) {
    const n = Number((dur[1] ?? "0").replace(",", "."));
    duration = /^(ч|час|h)/i.test(dur[2] ?? "") ? Math.round(n * 60) : Math.round(n);
    duration = Math.max(5, Math.min(16 * 60, duration));
    rest = rest.replace(dur[0], " ");
  }
  const title = rest.replace(/\s+/g, " ").trim();
  if (!title) return null;
  return { title: title.slice(0, 120), start, duration, category: guessCategory(title) };
}

/** The first free start ≥ ``from`` (snapped to 15 min) where ``duration`` fits, or ``from``. */
export function nextFree(blocks: Pick<PlannerBlock, "start_min" | "duration_min" | "status">[], from: number, duration: number): number {
  let at = Math.ceil(from / STEP) * STEP;
  const busy = blocks
    .filter((b) => b.status !== "skipped")
    .map((b) => [b.start_min, b.start_min + b.duration_min] as const)
    .sort((a, b) => a[0] - b[0]);
  for (const [s, e] of busy) {
    if (at + duration <= s) break;
    if (at < e) at = Math.ceil(e / STEP) * STEP;
  }
  return clampStart(at, duration);
}

// --- the timeline's rows ---------------------------------------------------------------------

export type Row =
  | { kind: "block"; at: number; block: PlannerBlock }
  | { kind: "agent"; at: number; run: PlannerAgentRun }
  | { kind: "gap"; at: number; minutes: number }
  | { kind: "now"; at: number };

export const MIN_GAP = 30;

/** Blocks, agent runs, free time between blocks (≥ 30 min) and the "now" line, in time order. */
export function timelineRows(blocks: PlannerBlock[], runs: PlannerAgentRun[], now: number | null): Row[] {
  const rows: Row[] = [];
  const sorted = [...blocks].sort((a, b) => a.start_min - b.start_min);
  let end: number | null = null;
  for (const b of sorted) {
    if (end !== null && b.status !== "skipped" && b.start_min - end >= MIN_GAP) {
      rows.push({ kind: "gap", at: end, minutes: b.start_min - end });
    }
    rows.push({ kind: "block", at: b.start_min, block: b });
    if (b.status !== "skipped") end = Math.max(end ?? 0, b.start_min + b.duration_min);
  }
  for (const run of runs) rows.push({ kind: "agent", at: run.start_min, run });
  if (now !== null) rows.push({ kind: "now", at: now });
  const order = { gap: 0, now: 1, agent: 2, block: 3 } as const;
  return rows.sort((a, b) => a.at - b.at || order[a.kind] - order[b.kind]);
}

/**
 * Whether a block's end time is written under its start. Not when the next time on the left comes
 * sooner than half an hour after it: an agent run inside the block (11:30 above 09:15) would break
 * the time order, and 13:15 right above 13:30 is only clutter.
 */
export function showsEnd(rows: Row[], index: number): boolean {
  const row = rows[index];
  if (row?.kind !== "block" || row.block.duration_min < 45) return false;
  const end = row.block.start_min + row.block.duration_min;
  const next = rows.slice(index + 1).find((r) => r.kind !== "gap");
  return !next || next.at >= end + MIN_GAP;
}

/** The pill's height: longer blocks are taller, within reason (Structured's look). */
export function pillHeight(duration: number): number {
  return Math.round(Math.max(44, Math.min(132, 30 + duration * 0.55)));
}
