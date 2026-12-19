"use client";

import type { SleepItemOut, SleepRunOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";

import { Check, Moon, RotateCcw, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { episodeKeys } from "@/lib/api/episodes";
import { decideHelpPreference, helpKeys } from "@/lib/api/help";
import { memoryKeys } from "@/lib/api/memories";
import { decideObservation, getSleepJournal, sleepItemAction, sleepKeys } from "@/lib/api/memory-sleep";
import { profileKeys } from "@/lib/api/profile";
import { cn } from "@/lib/utils";

import { factTitles, runState, summaryParts } from "./sleep-journal";

const small = "relative hit-area";

function useRefresh() {
  const queryClient = useQueryClient();
  return () => {
    for (const key of [sleepKeys.all, memoryKeys.all, episodeKeys.all, helpKeys.all, profileKeys.all]) {
      void queryClient.invalidateQueries({ queryKey: key });
    }
  };
}

function quoted(titles: string[]) {
  return titles.map((t) => `«${t}»`).join(", ");
}

/** One change of a tidy-up, in words, with its way back (undo) or the owner's yes/no. */
function SleepItem({ run, item }: { run: SleepRunOut; item: SleepItemOut }) {
  const t = useTranslations("sleep");
  const toMessage = useErrorMessage();
  const refresh = useRefresh();
  const act = useMutation({
    mutationFn: (work: () => Promise<unknown>) => work(),
    onSuccess: refresh,
    onError: refresh, // a 409 means it changed meanwhile: show the fresh state
  });
  const facts = quoted(factTitles(item, t("gone")));
  const proposed = item.status === "proposed";
  const undone = item.status === "undone";
  const rejected = item.status === "rejected" || item.status === "off";

  let text: string;
  switch (item.kind) {
    case "merge":
      text = t("item.merge", { facts, into: item.memory?.title ?? t("gone") });
      break;
    case "merge_proposed":
      text = t("item.mergeProposed", { facts, into: item.title ?? "" });
      break;
    case "close":
      text = t("item.close", { facts });
      break;
    case "episode":
      text = t("item.episode", { facts });
      break;
    case "observation":
      text = item.observation?.text ?? "";
      break;
    case "help":
      text = t("item.help", { rule: item.preference?.text ?? "" });
      break;
    case "profile":
      text = t("item.profile", { n: item.blocks?.length ?? 0 });
      break;
    default:
      text = item.kind;
  }
  const observation = item.observation;
  const kindLabel = observation ? t(`kinds.${observation.kind as "pattern" | "mood" | "habit"}`) : null;

  return (
    <li className={cn("flex flex-col gap-2 py-3", (undone || rejected) && "opacity-60")} data-sleep-item={item.kind}>
      <p className="text-sm break-words">
        {kindLabel && <span className="mr-1.5 rounded-full border px-2 py-0.5 text-xs text-muted-foreground">{kindLabel}</span>}
        {text}
      </p>
      {item.kind === "observation" && proposed && <p className="text-xs text-muted-foreground">{t("observationHint")}</p>}
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        {undone && <span>{t("status.undone")}</span>}
        {rejected && <span>{t("status.rejected")}</span>}
        {item.status === "accepted" && item.kind === "observation" && <span>{t("status.observationAccepted")}</span>}
        {item.status === "active" && <span>{t("status.ruleActive")}</span>}
        {item.can_undo && (
          <Button
            size="sm"
            variant="outline"
            className={small}
            disabled={act.isPending}
            onClick={() => act.mutate(() => sleepItemAction(run.id, item.id, "undo"))}
          >
            <RotateCcw /> {t("undo")}
          </Button>
        )}
        {proposed && (
          <>
            <Button
              size="sm"
              className={small}
              disabled={act.isPending}
              onClick={() =>
                act.mutate(() =>
                  item.kind === "observation" && observation
                    ? decideObservation(observation.id, true)
                    : item.kind === "help" && item.preference
                      ? decideHelpPreference(item.preference.id, true)
                      : sleepItemAction(run.id, item.id, "accept"),
                )
              }
            >
              <Check /> {t("accept")}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className={small}
              disabled={act.isPending}
              onClick={() =>
                act.mutate(() =>
                  item.kind === "observation" && observation
                    ? decideObservation(observation.id, false)
                    : item.kind === "help" && item.preference
                      ? decideHelpPreference(item.preference.id, false)
                      : sleepItemAction(run.id, item.id, "reject"),
                )
              }
            >
              <X /> {t("reject")}
            </Button>
          </>
        )}
        {item.kind === "observation" && observation && !proposed && (
          <Button
            size="sm"
            variant="ghost"
            className={small}
            disabled={act.isPending}
            onClick={() => act.mutate(() => decideObservation(observation.id, observation.status !== "accepted"))}
          >
            {observation.status === "accepted" ? t("forgetObservation") : t("acceptAfterAll")}
          </Button>
        )}
      </div>
      {act.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(act.error).message}
        </p>
      )}
    </li>
  );
}

function SleepRun({ run, open }: { run: SleepRunOut; open: boolean }) {
  const t = useTranslations("sleep");
  const format = useFormatter();
  const state = runState(run);
  const parts = summaryParts(run);
  const when = format.dateTime(new Date(run.started_at), { dateStyle: "medium", timeStyle: "short" });
  const sentence = parts.length
    ? t("summary", { parts: parts.map((p) => t(`parts.${p.key}`, { n: p.n })).join(", ") })
    : t("nothing");

  return (
    <details open={open} className="group bg-surface px-4 pixel-frame" data-sleep-run={run.id}>
      <summary className="flex cursor-pointer list-none flex-col gap-0.5 py-3 [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2 font-medium">
          <Moon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
          <span className="break-words">{state === "running" ? t("running") : sentence}</span>
        </span>
        <span className="text-xs text-muted-foreground">
          {when}
          {state === "stopped" && ` · ${t(`stopped.${run.stopped as "max_calls" | "max_usd" | "budget" | "model_unpriced"}`)}`}
        </span>
        {state === "error" && (
          <span role="alert" className="text-xs text-destructive">
            {run.error === "interrupted" ? t("interrupted") : t("failed", { code: run.error ?? "" })}
          </span>
        )}
      </summary>
      {run.items.length > 0 && (
        <ul className="divide-y border-t pb-1">
          {run.items.map((item) => (
            <SleepItem key={item.id} run={run} item={item} />
          ))}
        </ul>
      )}
    </details>
  );
}

/** Settings → memory: «Пока вы молчали, я…» — what the tidy-ups changed, with undo per item and
 * yes/no for what they only propose. The newest run is open. */
export function SleepJournalPanel() {
  const t = useTranslations("sleep");
  const journal = useQuery({ queryKey: sleepKeys.all, queryFn: ({ signal }) => getSleepJournal(signal) });
  if (journal.isPending) return <LoadingState />;
  if (journal.isError) return <ErrorState error={journal.error} onRetry={() => void journal.refetch()} />;
  const { enabled, runs } = journal.data;
  return (
    <div className="flex flex-col gap-3">
      {!enabled && <p className="text-sm text-muted-foreground">{t("off")}</p>}
      {runs.length === 0 ? (
        enabled && <p className="text-sm text-muted-foreground">{t("empty")}</p>
      ) : (
        runs.map((run, i) => <SleepRun key={run.id} run={run} open={i === 0} />)
      )}
    </div>
  );
}
