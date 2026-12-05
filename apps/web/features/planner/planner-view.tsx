"use client";

import type { PlannerBlock, PlannerDay, PlannerDays } from "@moloko/shared-types";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocale, useNow, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { Bot, CalendarDays, ChevronLeft, ChevronRight, ListChecks, Plus } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { SchedulesView } from "@/features/schedules/schedules-view";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { createBlock, getDays, plannerKeys } from "@/lib/api/planner";
import { cn } from "@/lib/utils";

import { BlockDialog, type Editing } from "./block-dialog";
import { CATEGORIES } from "./categories";
import { CheckIn, NoteField } from "./day-notes";
import { HabitsRow } from "./habits";
import { RitualsCard } from "./rituals-card";
import { addDays, formatDay, isoDay, nextFree, parseQuickAdd, weekStart } from "./time";
import { Timeline } from "./timeline";
import { useCheckHabit, useDeleteBlock, usePutNote, useUpdateBlock } from "./use-planner";
import { WeekView } from "./week-view";

type Tab = "day" | "week" | "agents";
const TEMPLATES = [
  { key: "wake", start: 7 * 60, duration: 30, category: "morning" },
  { key: "coding", start: 10 * 60, duration: 120, category: "coding" },
  { key: "sport", start: 18 * 60, duration: 60, category: "sport" },
  { key: "chess", start: 20 * 60, duration: 30, category: "chess" },
  { key: "tiktok", start: 15 * 60, duration: 60, category: "tiktok" },
  { key: "sleep", start: 23 * 60, duration: 60, category: "sleep" },
] as const;

export function PlannerView() {
  const t = useTranslations("planner");
  const [tab, setTab] = useState<Tab>("day");
  const [picked, setPicked] = useState<string | null>(null);
  const browserToday = isoDay(new Date());
  const start = weekStart(picked ?? browserToday);
  const key = plannerKeys.days(start, 7);
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => getDays(start, 7, signal),
    placeholderData: keepPreviousData,
    refetchInterval: 5 * 60_000,
  });
  const data = query.data;
  const selected = picked ?? data?.today ?? browserToday;

  const tabs: { id: Tab; label: string; icon: typeof Bot }[] = [
    { id: "day", label: t("tabDay"), icon: ListChecks },
    { id: "week", label: t("tabWeek"), icon: CalendarDays },
    { id: "agents", label: t("tabAgents"), icon: Bot },
  ];

  return (
    <div className="flex flex-col gap-4">
      <div role="tablist" aria-label={t("views")} className="grid grid-cols-3 gap-1 rounded-xl bg-muted p-1">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            role="tab"
            type="button"
            id={`planner-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`planner-panel-${id}`}
            onClick={() => setTab(id)}
            className={cn(
              "flex h-9 items-center justify-center gap-1.5 rounded-lg text-sm font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring",
              tab === id ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="size-4" />
            {label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`planner-panel-${tab}`} aria-labelledby={`planner-tab-${tab}`}>
        {tab === "agents" ? (
          <SchedulesView />
        ) : query.isError && !data ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : !data ? (
          <LoadingState rows={5} />
        ) : tab === "week" ? (
          <WeekView
            data={data}
            selected={selected}
            onPick={(day) => {
              setPicked(day);
              setTab("day");
            }}
          />
        ) : (
          <DayPanel data={data} updatedAt={query.dataUpdatedAt} dataKey={key} selected={selected} onPick={setPicked} />
        )}
      </div>
    </div>
  );
}

function WeekStrip({ data, selected, onPick }: { data: PlannerDays; selected: string; onPick: (day: string) => void }) {
  const t = useTranslations("planner");
  const locale = useLocale();
  return (
    <div className="flex items-center gap-1">
      <Button variant="ghost" size="icon" className="shrink-0" onClick={() => onPick(addDays(selected, -7))} aria-label={t("prevWeek")}>
        <ChevronLeft />
      </Button>
      <ol className="grid min-w-0 flex-1 grid-cols-7 gap-0.5">
        {(data.days ?? []).map((d) => {
          const on = d.day === selected;
          const busy = d.blocks.some((b) => b.status !== "skipped");
          return (
            <li key={d.day}>
              <button
                type="button"
                onClick={() => onPick(d.day)}
                aria-current={on ? "date" : undefined}
                aria-label={formatDay(d.day, locale, { weekday: "long", day: "numeric", month: "long" })}
                className={cn(
                  "flex w-full flex-col items-center gap-0.5 rounded-xl py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  on ? "bg-primary text-primary-foreground" : "hover:bg-accent",
                )}
              >
                <span className={cn("text-[11px] uppercase", !on && "text-muted-foreground")}>{formatDay(d.day, locale, { weekday: "short" }).slice(0, 2)}</span>
                <span className={cn("text-base leading-none font-semibold tabular-nums", d.day === data.today && !on && "text-destructive")}>
                  {formatDay(d.day, locale, { day: "numeric" })}
                </span>
                <span aria-hidden className={cn("size-1 rounded-full", busy ? (on ? "bg-primary-foreground" : "bg-foreground/50") : "bg-transparent")} />
              </button>
            </li>
          );
        })}
      </ol>
      <Button variant="ghost" size="icon" className="shrink-0" onClick={() => onPick(addDays(selected, 7))} aria-label={t("nextWeek")}>
        <ChevronRight />
      </Button>
    </div>
  );
}

function QuickAdd({ day, blocks, fromMin, onAdded }: { day: string; blocks: PlannerBlock[]; fromMin: number; onAdded: () => void }) {
  const t = useTranslations("planner");
  const toMessage = useErrorMessage();
  const [text, setText] = useState("");
  const add = useMutation({
    mutationFn: () => {
      const q = parseQuickAdd(text);
      if (!q) throw new Error("empty");
      return createBlock({
        day,
        title: q.title,
        category: q.category,
        duration_min: q.duration,
        start_min: q.start ?? nextFree(blocks, fromMin, q.duration),
      });
    },
    onSuccess: () => {
      setText("");
      onAdded();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    if (parseQuickAdd(text)) add.mutate();
    else document.getElementById("planner-quick")?.focus();
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-1">
      <div className="flex gap-2">
        <label htmlFor="planner-quick" className="sr-only">
          {t("quickAdd")}
        </label>
        <Input
          id="planner-quick"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={t("quickPlaceholder")}
          className="h-11 text-base sm:text-sm"
          enterKeyHint="done"
          autoComplete="off"
        />
        {/* Never greyed out (it read as broken in the dark theme): an empty line just focuses the field. */}
        <Button type="submit" className="h-11 shrink-0" disabled={add.isPending} aria-label={t("add")}>
          <Plus />
          <span className="max-sm:sr-only">{t("add")}</span>
        </Button>
      </div>
      {add.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(add.error).message}
        </p>
      )}
    </form>
  );
}

function DayPanel({
  data,
  updatedAt,
  dataKey,
  selected,
  onPick,
}: {
  data: PlannerDays;
  updatedAt: number;
  dataKey: readonly unknown[];
  selected: string;
  onPick: (day: string) => void;
}) {
  const t = useTranslations("planner");
  const locale = useLocale();
  const queryClient = useQueryClient();
  const clock = useNow({ updateInterval: 60_000 });
  const [editing, setEditing] = useState<Editing | null>(null);
  const move = useUpdateBlock(dataKey);
  const remove = useDeleteBlock(dataKey);
  const check = useCheckHabit(dataKey);
  const note = usePutNote(dataKey);
  const day: PlannerDay | undefined = (data.days ?? []).find((d) => d.day === selected);
  if (!day) return <LoadingState rows={4} />;

  const isToday = selected === data.today;
  const nowMin = Math.min(24 * 60 - 1, data.now_min + Math.max(0, Math.floor((clock.getTime() - updatedAt) / 60_000)));
  const live = day.blocks.filter((b) => b.status !== "skipped");
  const done = live.filter((b) => b.status === "done").length;
  const past = selected < data.today;
  const evening = past || (isToday && nowMin >= 17 * 60) || !!day.note.review;
  const fromMin = isToday ? nowMin : 8 * 60;
  const title = isToday
    ? t("today")
    : selected === addDays(data.today, 1)
      ? t("tomorrow")
      : selected === addDays(data.today, -1)
        ? t("yesterday")
        : formatDay(selected, locale, { weekday: "long" });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: plannerKeys.all });

  return (
    <div className="flex flex-col gap-5">
      <WeekStrip data={data} selected={selected} onPick={onPick} />
      <div className="flex items-end justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-xl font-semibold first-letter:uppercase">{title}</h2>
          <p className="text-sm text-muted-foreground first-letter:uppercase">
            {formatDay(selected, locale, { weekday: isToday ? "long" : undefined, day: "numeric", month: "long" })}
          </p>
        </div>
        {live.length > 0 && (
          <p className="shrink-0 text-sm text-muted-foreground tabular-nums" aria-live="polite">
            {t("doneOf", { done, total: live.length })}
          </p>
        )}
      </div>
      <HabitsRow
        habits={data.habits}
        days={day.habits}
        canCheck={selected <= data.today}
        onCheck={(h, count) => check.mutate({ habit: h.id, day: selected, count })}
      />
      {selected <= data.today && <CheckIn note={day.note} onSave={(body) => note.mutate({ day: selected, body })} />}
      <NoteField key={`${selected}-plan-${day.note.plan}`} kind="plan" value={day.note.plan ?? ""} onSave={(body) => note.mutate({ day: selected, body })} />
      <section aria-labelledby="planner-timeline" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <h2 id="planner-timeline" className="text-sm font-semibold">
            {t("timeline")}
          </h2>
          <Button size="sm" variant="outline" onClick={() => setEditing({ day: selected, start: nextFree(day.blocks, fromMin, 60) })}>
            <Plus /> {t("newBlock")}
          </Button>
        </div>
        <QuickAdd day={selected} blocks={day.blocks} fromMin={fromMin} onAdded={refresh} />
        {day.blocks.length === 0 && day.agent_runs.length === 0 ? (
          <Card className="flex flex-col gap-3 p-4">
            <p className="text-sm font-medium">{t("emptyDay")}</p>
            <p className="text-xs text-muted-foreground">{t("emptyDayHint")}</p>
          </Card>
        ) : (
          <Timeline
            blocks={day.blocks}
            runs={day.agent_runs}
            now={isToday ? nowMin : null}
            onOpen={(block) => setEditing({ block })}
            onAddAt={(start) => setEditing({ day: selected, start })}
            onMove={(b, start) => move.mutate({ id: b.id, body: { start_min: start } })}
            onToggle={(b) => move.mutate({ id: b.id, body: { status: b.status === "done" ? "planned" : "done" } })}
          />
        )}
        <div className="flex flex-wrap gap-1.5" aria-label={t("templates")}>
          {TEMPLATES.map((tpl) => {
            const Icon = CATEGORIES[tpl.category].icon;
            return (
              <button
                key={tpl.key}
                type="button"
                onClick={() =>
                  setEditing({ day: selected, start: tpl.start, title: t(`tpl.${tpl.key}`), duration: tpl.duration, category: tpl.category })
                }
                className={cn("flex h-8 items-center gap-1.5 rounded-full px-3 text-xs font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring", CATEGORIES[tpl.category].soft)}
              >
                <Icon className="size-3.5" /> {t(`tpl.${tpl.key}`)}
              </button>
            );
          })}
        </div>
      </section>
      {evening && (
        <NoteField key={`${selected}-review-${day.note.review}`} kind="review" value={day.note.review ?? ""} onSave={(body) => note.mutate({ day: selected, body })} />
      )}
      <RitualsCard />
      {(move.error ?? remove.error ?? check.error ?? note.error) && (
        <p role="alert" className="text-sm text-destructive">
          {t("saveFailed")}
        </p>
      )}
      <BlockDialog editing={editing} onClose={() => setEditing(null)} onDelete={(b) => remove.mutate(b)} />
    </div>
  );
}
