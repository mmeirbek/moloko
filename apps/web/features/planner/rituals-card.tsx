"use client";

import type { PlannerRituals } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useId } from "react";

import { Moon, Send, Sunrise } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { getRituals, plannerKeys, putRituals, ritualNow } from "@/lib/api/planner";
import { cn } from "@/lib/utils";

function Switch({ on, label, onChange }: { on: boolean; label: string; onChange: (on: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={() => onChange(!on)}
      className={cn(
        "relative hit-area inline-flex h-6 w-11 shrink-0 items-center rounded-full px-0.5 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring",
        on ? "bg-grass" : "bg-input",
      )}
    >
      <span aria-hidden className={cn("size-5 rounded-full bg-white shadow transition-transform", on && "translate-x-5")} />
    </button>
  );
}

/** moloko writes first: "what's the plan" in the morning, "how did it go" in the evening. */
export function RitualsCard() {
  const t = useTranslations("planner");
  const uid = useId();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: plannerKeys.rituals, queryFn: ({ signal }) => getRituals(signal) });
  const save = useMutation({
    mutationFn: putRituals,
    onSuccess: (out) => queryClient.setQueryData(plannerKeys.rituals, out),
  });
  const run = useMutation({ mutationFn: ritualNow });
  if (!query.data) return null;
  const raw = query.data.rituals;
  const r: Required<PlannerRituals> = {
    morning: raw.morning ?? true,
    morning_time: raw.morning_time ?? "08:00",
    evening: raw.evening ?? true,
    evening_time: raw.evening_time ?? "21:30",
  };
  const set = (patch: Partial<PlannerRituals>) => save.mutate({ ...r, ...patch });
  const blocked = query.data.blocked;
  const error = save.error ?? run.error;

  const rows = [
    { kind: "morning" as const, icon: Sunrise, on: r.morning, time: r.morning_time, onKey: "morning", timeKey: "morning_time" },
    { kind: "evening" as const, icon: Moon, on: r.evening, time: r.evening_time, onKey: "evening", timeKey: "evening_time" },
  ];
  return (
    <Card className="flex flex-col gap-3 p-4" data-testid="planner-rituals">
      <div>
        <h2 className="text-sm font-semibold">{t("rituals")}</h2>
        <p className="text-xs text-muted-foreground">{t("ritualsHint")}</p>
      </div>
      {blocked && (
        <p className="rounded-lg bg-muted px-3 py-2 text-xs">
          {t(`blocked.${blocked}`)}{" "}
          <Link href="/settings" className="underline">
            {t("openSettings")}
          </Link>
        </p>
      )}
      <ul className="flex flex-col gap-2">
        {rows.map(({ kind, icon: Icon, on, time, onKey, timeKey }) => (
          <li key={kind} className="flex items-start gap-3">
            <Icon className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium">{t(`${kind}Ritual`)}</p>
              <p className="text-xs text-muted-foreground">{t(`${kind}RitualHint`)}</p>
              <div className="mt-2 flex items-center gap-1">
                <label htmlFor={`${uid}-${kind}`} className="sr-only">
                  {t("ritualTime", { what: t(`${kind}Ritual`) })}
                </label>
                <Input
                  id={`${uid}-${kind}`}
                  type="time"
                  value={time}
                  disabled={!on}
                  onChange={(e) => e.target.value && set({ [timeKey]: e.target.value })}
                  className="h-9 w-[6.5rem] text-sm"
                />
                <Button size="sm" variant="ghost" disabled={!!blocked || run.isPending} onClick={() => run.mutate(kind)}>
                  <Send /> {t("tryNow")}
                </Button>
              </div>
            </div>
            <Switch on={on} label={t(`${kind}Ritual`)} onChange={(v) => set({ [onKey]: v })} />
          </li>
        ))}
      </ul>
      {run.data && (
        <p role="status" className="text-xs text-muted-foreground">
          {run.data.sent ? t("ritualSent") : t("ritualSilent")}{" "}
          <Link href="/chat" className="underline">
            {t("openChat")}
          </Link>
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </Card>
  );
}
