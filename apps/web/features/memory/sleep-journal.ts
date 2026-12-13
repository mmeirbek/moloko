import type { SleepItemOut, SleepRunOut } from "@moloko/shared-types";

/** What the owner still has to answer in a run: proposals waiting for a yes or no. */
export function waiting(run: SleepRunOut): number {
  return run.items.filter((i) => i.status === "proposed").length;
}

/** The parts of the run's sentence «Пока вы молчали, я: объединил 3 факта, закрыл 2, предлагаю 1 вывод»,
 * as message keys with their counts; empty when the run changed nothing. Pure: tested. */
export function summaryParts(run: SleepRunOut): { key: "merged" | "closed" | "proposed"; n: number }[] {
  const parts: { key: "merged" | "closed" | "proposed"; n: number }[] = [];
  if (run.merged) parts.push({ key: "merged", n: run.merged });
  if (run.closed) parts.push({ key: "closed", n: run.closed });
  if (run.proposed) parts.push({ key: "proposed", n: run.proposed });
  return parts;
}

/** How a run ended, for its status line: still running, failed, stopped at a cap, or done. */
export function runState(run: SleepRunOut): "running" | "error" | "stopped" | "done" {
  if (!run.finished_at) return "running";
  if (run.error) return "error";
  if (run.stopped) return "stopped";
  return "done";
}

/** Titles of the facts an item is about, with a placeholder for facts deleted since. */
export function factTitles(item: SleepItemOut, gone: string): string[] {
  return (item.facts ?? []).map((f) => f.title ?? gone);
}
