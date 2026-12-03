import type { MemoryOpOut, MemoryUsedOut } from "@moloko/shared-types";

export type UsedKind = "facts" | "profile" | "episodes" | "prefs" | "observations" | "recall";
export interface UsedPart {
  kind: UsedKind;
  count: number;
}

const ORDER: UsedKind[] = ["facts", "profile", "episodes", "prefs", "observations", "recall"];

/** The collapsed line under an answer: what kinds of memory it used and how many of each
 * (only kinds it used, in a fixed order). Pure: tested. */
export function usedSummary(used: MemoryUsedOut | null | undefined): UsedPart[] {
  if (!used) return [];
  const counts: Record<UsedKind, number> = {
    facts: used.facts?.length ?? 0,
    profile: used.profile?.length ?? 0,
    episodes: used.episodes?.length ?? 0,
    prefs: used.prefs?.length ?? 0,
    observations: used.observations?.length ?? 0,
    recall: used.recall?.length ?? 0,
  };
  return ORDER.filter((kind) => counts[kind] > 0).map((kind) => ({ kind, count: counts[kind] }));
}

/** The numbers an answer may cite as [n]: its facts and its recall sources (numbered after
 * the facts). Episodes are numbered on their own and are not cited. Pure: tested. */
export function citable(used: MemoryUsedOut | null | undefined): Set<number> {
  const numbers = new Set<number>();
  for (const f of used?.facts ?? []) numbers.add(f.n);
  for (const r of used?.recall ?? []) if (r.n != null) numbers.add(r.n);
  return numbers;
}

/** Searches collapse into one line; changes are shown in full, each with its undo. */
export function splitOps(ops: MemoryOpOut[] | null | undefined): { searches: MemoryOpOut[]; changes: MemoryOpOut[] } {
  const all = ops ?? [];
  return { searches: all.filter((o) => o.op === "search"), changes: all.filter((o) => o.op !== "search") };
}

/** Changes that «Отменить всё» would undo. */
export function undoable(ops: MemoryOpOut[] | null | undefined): MemoryOpOut[] {
  return (ops ?? []).filter((o) => o.op !== "search" && o.undo && !o.undone);
}
