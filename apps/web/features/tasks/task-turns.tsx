"use client";

import type { TurnOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";

import { Ban, Check, Loader2, X } from "@/components/icons";
import { shortText } from "@/lib/notifications/text";
import { taskKeys, taskTurns } from "@/lib/api/agents";

/** Seconds a turn took (null while it runs or when the times are unknown). */
export function turnSeconds(turn: Pick<TurnOut, "started_at" | "finished_at">): number | null {
  if (!turn.started_at || !turn.finished_at) return null;
  const ms = new Date(turn.finished_at).getTime() - new Date(turn.started_at).getTime();
  return ms >= 0 ? Math.round(ms / 100) / 10 : null;
}

function TurnStatus({ status }: { status: string }) {
  if (status === "running") return <Loader2 className="size-3.5 shrink-0 animate-spin text-sky" aria-hidden />;
  if (status === "completed") return <Check className="size-3.5 shrink-0 text-grass" aria-hidden />;
  if (status === "interrupted") return <Ban className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />;
  return <X className="size-3.5 shrink-0 text-destructive" aria-hidden />;
}

/**
 * The run's turns (sprint 22): every model call — or every turn of Codex / Claude Code — with
 * its status, tokens, cost and time. A tap opens what the turn got and what it did.
 */
export function TaskTurns({ taskId }: { taskId: string }) {
  const t = useTranslations("tasks.turns");
  const format = useFormatter();
  const turns = useQuery({ queryKey: taskKeys.turns(taskId), queryFn: ({ signal }) => taskTurns(taskId, signal) });
  const list = turns.data ?? [];
  if (list.length === 0) return <p className="text-xs text-muted-foreground">{t("none")}</p>;
  return (
    <ol className="flex flex-col gap-1" data-testid="task-turns">
      {list.map((turn) => {
        const seconds = turnSeconds(turn);
        const tokens = Number(turn.usage?.input_tokens ?? 0) + Number(turn.usage?.output_tokens ?? 0);
        const actions = [
          ...turn.tool_calls.map((c) => String(c.name ?? "")),
          ...turn.items.map((i) => shortText(String(i.title ?? i.kind ?? ""), 60)),
        ].filter(Boolean);
        return (
          <li key={turn.id}>
            <details className="text-xs">
              <summary className="flex cursor-pointer items-center gap-1.5">
                <TurnStatus status={turn.status} />
                <span className="font-medium">{t("number", { n: turn.ordinal })}</span>
                <span className="min-w-0 truncate text-muted-foreground">
                  {[
                    t(`status.${turn.status}` as "status.completed"),
                    tokens > 0 ? t("tokens", { count: format.number(tokens) }) : null,
                    turn.cost_usd ? `$${format.number(turn.cost_usd, { maximumFractionDigits: 4 })}` : null,
                    seconds != null ? t("seconds", { s: format.number(seconds) }) : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </summary>
              <div className="mt-1 flex flex-col gap-1 border-l pl-3">
                {turn.model && <p className="text-muted-foreground break-all">{turn.model}</p>}
                {turn.input.length > 0 && (
                  <p className="break-words">
                    <span className="text-muted-foreground">{t("input")}: </span>
                    {turn.input.map((m) => shortText(String(m.text ?? ""), 140)).join(" · ")}
                  </p>
                )}
                {actions.length > 0 && (
                  <p className="break-words">
                    <span className="text-muted-foreground">{t("actions")}: </span>
                    {actions.join(", ")}
                  </p>
                )}
                {turn.output && (
                  <p className="break-words whitespace-pre-wrap">
                    <span className="text-muted-foreground">{t("output")}: </span>
                    {shortText(turn.output, 400)}
                  </p>
                )}
                {turn.error_code && <p className="text-destructive">{turn.error_code}</p>}
              </div>
            </details>
          </li>
        );
      })}
    </ol>
  );
}
