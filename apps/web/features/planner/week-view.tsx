"use client";

import type { PlannerDays } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";

import { Repeat, RotateCcw, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { deleteRoutine, listHabits, listRoutines, plannerKeys, updateHabit, updateRoutine } from "@/lib/api/planner";
import { cn } from "@/lib/utils";

import { CATEGORIES, HABIT_ICONS } from "./categories";
import { addDays, formatDay, hm } from "./time";

const BAR_FROM = 6 * 60; // the week bars show 06:00–24:00
const BAR_SPAN = 24 * 60 - BAR_FROM;

export function WeekView({ data, selected, onPick }: { data: PlannerDays; selected: string; onPick: (day: string) => void }) {
  const t = useTranslations("planner");
  const locale = useLocale();
  const first = data.days[0]?.day ?? selected;
  return (
    <div className="flex flex-col gap-6">
      <p className="-mb-4 text-sm font-medium text-muted-foreground">
        {formatDay(first, locale, { day: "numeric", month: "long" })} –{" "}
        {formatDay(addDays(first, 6), locale, { day: "numeric", month: "long" })}
      </p>
      <ul className="flex flex-col gap-2" aria-label={t("weekLabel")}>
        {data.days.map((d) => {
          const live = d.blocks.filter((b) => b.status !== "skipped");
          const done = live.filter((b) => b.status === "done").length;
          const habitsMet = d.habits.filter((h) => {
            const habit = data.habits.find((x) => x.id === h.habit_id);
            return habit && h.count >= habit.target;
          }).length;
          const isToday = d.day === data.today;
          return (
            <li key={d.day}>
              <button
                type="button"
                onClick={() => onPick(d.day)}
                className={cn(
                  "flex w-full items-center gap-3 rounded-2xl bg-surface p-3 text-left pixel-frame outline-none hover:bg-accent focus-visible:[--frame-color:var(--color-ring)]",
                  d.day === selected && "[--frame-color:var(--color-ring)]",
                )}
                data-testid="planner-week-day"
              >
                <span className={cn("flex w-11 shrink-0 flex-col items-center rounded-xl py-1", isToday && "bg-primary text-primary-foreground")}>
                  <span className="text-[11px] uppercase">{formatDay(d.day, locale, { weekday: "short" })}</span>
                  <span className="text-lg leading-tight font-semibold tabular-nums">{formatDay(d.day, locale, { day: "numeric" })}</span>
                </span>
                <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                  <span className="relative h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden>
                    {live.map((b) => {
                      const from = Math.max(b.start_min, BAR_FROM);
                      const to = b.start_min + b.duration_min;
                      if (to <= BAR_FROM) return null;
                      return (
                        <span
                          key={b.id}
                          className={cn("absolute inset-y-0 rounded-full", CATEGORIES[b.category].bar, b.status === "done" && "opacity-50")}
                          style={{ left: `${((from - BAR_FROM) / BAR_SPAN) * 100}%`, width: `${Math.max(1.5, ((to - from) / BAR_SPAN) * 100)}%` }}
                        />
                      );
                    })}
                  </span>
                  <span className="truncate text-xs text-muted-foreground">
                    {live.length === 0
                      ? t("weekEmpty")
                      : t("weekSummary", { blocks: live.length, done })}
                    {data.habits.length > 0 && ` · ${t("habitsMet", { met: habitsMet, total: data.habits.length })}`}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <Routines />
      <ArchivedHabits />

    </div>
  );
}

function Routines() {
  const t = useTranslations("planner");
  const locale = useLocale();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: plannerKeys.routines, queryFn: ({ signal }) => listRoutines(signal) });
  const refresh = () => queryClient.invalidateQueries({ queryKey: plannerKeys.all });
  const toggle = useMutation({ mutationFn: ({ id, active }: { id: string; active: boolean }) => updateRoutine(id, { active }), onSettled: refresh });
  const remove = useMutation({ mutationFn: deleteRoutine, onSettled: refresh });
  const routines = query.data ?? [];
  const monday = "2026-11-30";
  return (
    <section aria-labelledby="planner-routines" className="flex flex-col gap-2">
      <h2 id="planner-routines" className="flex items-center gap-1.5 text-sm font-semibold">
        <Repeat className="size-4" /> {t("routines")}
      </h2>
      {routines.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("routinesEmpty")}</p>
      ) : (
        <Card className="divide-y divide-border">
          {routines.map((r) => {
            const cat = CATEGORIES[r.category as keyof typeof CATEGORIES] ?? CATEGORIES.other;
            const Icon = cat.icon;
            const days = r.weekdays.length === 7 ? t("everyDay") : r.weekdays.map((n) => formatDay(addDays(monday, n - 1), locale, { weekday: "short" })).join(" ");
            return (
              <div key={r.id} className={cn("flex items-center gap-3 p-3", !r.active && "opacity-60")}>
                <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-full", cat.pill)}>
                  <Icon className="size-4" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">{r.title}</span>
                  <span className="block text-xs text-muted-foreground">
                    {hm(r.start_min)}–{hm(r.start_min + r.duration_min)} · {days}
                  </span>
                </span>
                <Button size="sm" variant="ghost" onClick={() => toggle.mutate({ id: r.id, active: !r.active })}>
                  {r.active ? t("pause") : t("resume")}
                </Button>
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label={t("deleteRoutine", { title: r.title })}
                  onClick={async () => {
                    const yes = await confirm({ title: t("deleteRoutine", { title: r.title }), description: t("deleteRoutineHint"), confirmLabel: t("delete"), destructive: true });
                    if (yes) remove.mutate(r.id);
                  }}
                >
                  <Trash2 />
                </Button>
              </div>
            );
          })}
        </Card>
      )}
    </section>
  );
}

function ArchivedHabits() {
  const t = useTranslations("planner");
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: plannerKeys.habits, queryFn: ({ signal }) => listHabits(signal) });
  const restore = useMutation({
    mutationFn: (id: string) => updateHabit(id, { archived: false }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: plannerKeys.all }),
  });
  const archived = (query.data ?? []).filter((h) => h.archived);
  if (archived.length === 0) return null;
  return (
    <section aria-labelledby="planner-archived" className="flex flex-col gap-2">
      <h2 id="planner-archived" className="text-sm font-semibold">
        {t("archivedHabits")}
      </h2>
      <ul className="flex flex-wrap gap-2">
        {archived.map((h) => {
          const Icon = HABIT_ICONS[h.icon].icon;
          return (
            <li key={h.id}>
              <Button size="sm" variant="outline" onClick={() => restore.mutate(h.id)} aria-label={t("restoreHabit", { title: h.title })}>
                <Icon /> {h.title} <RotateCcw />
              </Button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
