"use client";

import type { PlannerBlock, PlannerCategory } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Check, RotateCcw, Trash2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { createBlock, plannerKeys, updateBlock } from "@/lib/api/planner";
import { cn } from "@/lib/utils";

import { CATEGORIES, CATEGORY_ORDER } from "./categories";
import { addDays, DAY_MIN, formatDay, guessCategory, hm, isoWeekday, parseHm } from "./time";
import { TimeSelect } from "./time-select";
import { useDuration } from "./timeline";

const DURATIONS = [15, 30, 45, 60, 90, 120, 180];
const WEEK = [1, 2, 3, 4, 5, 6, 7];
const MONDAY = "2026-11-30"; // any Monday: weekday names come from it

export type Editing = { block: PlannerBlock } | { day: string; start: number; title?: string; duration?: number; category?: PlannerCategory };

export function BlockDialog({
  editing,
  onClose,
  onDelete,
}: {
  editing: Editing | null;
  onClose: () => void;
  onDelete: (b: PlannerBlock) => void;
}) {
  const titleId = useId();
  return (
    <Dialog open={editing !== null} onClose={onClose} labelledBy={titleId} data-testid="planner-block-dialog">
      {editing && <Form key={"block" in editing ? editing.block.id : `${editing.day}${editing.start}`} editing={editing} titleId={titleId} onClose={onClose} onDelete={onDelete} />}
    </Dialog>
  );
}

function Form({
  editing,
  titleId,
  onClose,
  onDelete,
}: {
  editing: Editing;
  titleId: string;
  onClose: () => void;
  onDelete: (b: PlannerBlock) => void;
}) {
  const t = useTranslations("planner");
  const locale = useLocale();
  const uid = useId();
  const duration = useDuration();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const block = "block" in editing ? editing.block : null;
  const [title, setTitle] = useState(block?.title ?? ("title" in editing ? (editing.title ?? "") : ""));
  const [category, setCategory] = useState<PlannerCategory | null>(block?.category ?? ("category" in editing ? (editing.category ?? null) : null));
  const [day, setDay] = useState(block?.day ?? ("day" in editing ? editing.day : ""));
  const [start, setStart] = useState(hm(block?.start_min ?? ("start" in editing ? editing.start : 9 * 60)));
  const [minutes, setMinutes] = useState(block?.duration_min ?? ("duration" in editing ? (editing.duration ?? 60) : 60));
  const [note, setNote] = useState(block?.note ?? "");
  const [repeat, setRepeat] = useState<number[]>([]);
  const cat = category ?? guessCategory(title);
  // The day in the app's language (a native date field follows the browser's): two weeks either side.
  const origin = block?.day ?? ("day" in editing ? editing.day : day);
  const dayChoices = Array.from({ length: 29 }, (_, i) => addDays(origin, i - 14));
  const startMin = parseHm(start);
  const tooLong = startMin !== null && startMin + minutes > DAY_MIN;

  const save = useMutation({
    mutationFn: (status?: PlannerBlock["status"]) => {
      const fields = { title: title.trim(), category: cat, start_min: startMin ?? 0, duration_min: minutes, note: note.trim() };
      if (block) return updateBlock(block.id, { ...fields, day, ...(status ? { status } : {}) });
      return createBlock({ ...fields, day, repeat_weekdays: repeat });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: plannerKeys.all });
      onClose();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    if (title.trim() && startMin !== null && !tooLong) save.mutate(undefined);
  }

  const weekday = (n: number) => formatDay(addDays(MONDAY, n - 1), locale, { weekday: "short" });
  return (
    <form onSubmit={submit} className="flex flex-col gap-4 p-5">
      <div className="flex items-start justify-between gap-3">
        <h2 id={titleId} className="text-lg font-semibold">
          {block ? t("editBlock") : t("newBlock")}
        </h2>
        <Button type="button" variant="ghost" size="icon" onClick={onClose} aria-label={t("close")}>
          <X />
        </Button>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("blockTitle")}</Label>
        <Input
          id={`${uid}-title`}
          value={title}
          maxLength={120}
          onChange={(e) => setTitle(e.target.value)}
          placeholder={t("titlePlaceholder")}
          className="h-11 text-base"
          autoFocus={!block}
          required
        />
      </div>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">{t("category")}</legend>
        <div className="grid grid-cols-6 gap-1.5">
          {CATEGORY_ORDER.map((c) => {
            const Icon = CATEGORIES[c].icon;
            const on = c === cat;
            return (
              <button
                key={c}
                type="button"
                aria-pressed={on}
                title={t(`cat.${c}`)}
                onClick={() => setCategory(c)}
                className={cn(
                  "flex flex-col items-center gap-1 rounded-xl px-0.5 py-1.5 text-[10px] leading-tight outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  on ? CATEGORIES[c].soft + " font-semibold" : "text-muted-foreground hover:bg-accent",
                )}
              >
                <span className={cn("flex size-8 items-center justify-center rounded-full", on ? CATEGORIES[c].pill : "bg-muted")}>
                  <Icon className="size-4" />
                </span>
                <span className="w-full truncate text-center">{t(`cat.${c}`)}</span>
              </button>
            );
          })}
        </div>
      </fieldset>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1.5">
          <span className="text-sm font-medium">{t("start")}</span>
          <TimeSelect value={start} onChange={setStart} label={t("start")} />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-day`}>{t("day")}</Label>
          <select
            id={`${uid}-day`}
            value={day}
            onChange={(e) => setDay(e.target.value)}
            className="h-11 rounded-lg bg-card px-2 text-base pixel-frame focus-visible:outline-none focus-visible:[--frame-color:var(--color-ring)] sm:text-sm"
          >
            {dayChoices.map((d) => (
              <option key={d} value={d}>
                {formatDay(d, locale, { weekday: "short", day: "numeric", month: "short" })}
              </option>
            ))}
          </select>
        </div>
      </div>
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium">{t("duration")}</legend>
        <div className="flex flex-wrap gap-1.5">
          {DURATIONS.map((d) => (
            <button
              key={d}
              type="button"
              aria-pressed={minutes === d}
              onClick={() => setMinutes(d)}
              className={cn(
                "h-9 rounded-full px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
                minutes === d ? "bg-primary text-primary-foreground" : "bg-muted hover:bg-accent",
              )}
            >
              {duration(d)}
            </button>
          ))}
        </div>
        {tooLong && <p className="mt-1.5 text-xs text-destructive">{t("pastMidnight")}</p>}
      </fieldset>
      {!block && (
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium">{t("repeat")}</legend>
          <div className="grid grid-cols-7 gap-1">
            {WEEK.map((n) => {
              const on = repeat.includes(n);
              return (
                <button
                  key={n}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setRepeat(on ? repeat.filter((x) => x !== n) : [...repeat, n].sort())}
                  className={cn(
                    "h-9 rounded-lg text-xs capitalize outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    on ? "bg-primary text-primary-foreground" : "bg-muted hover:bg-accent",
                    n === isoWeekday(day) && !on && "ring-1 ring-input",
                  )}
                >
                  {weekday(n)}
                </button>
              );
            })}
          </div>
          <p className="mt-1.5 text-xs text-muted-foreground">{repeat.length ? t("repeatHint") : t("repeatNone")}</p>
        </fieldset>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-note`}>{t("note")}</Label>
        <textarea
          id={`${uid}-note`}
          value={note}
          maxLength={2000}
          rows={2}
          onChange={(e) => setNote(e.target.value)}
          className="rounded-lg bg-card px-3 py-2 text-base pixel-frame focus-visible:outline-none focus-visible:[--frame-color:var(--color-ring)] sm:text-sm"
        />
      </div>
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={save.isPending || !title.trim() || startMin === null || tooLong} className="h-11 flex-1 sm:flex-none">
          {block ? t("save") : t("add")}
        </Button>
        {block && block.status === "planned" && (
          <Button type="button" variant="outline" className="h-11" onClick={() => save.mutate("done")} disabled={save.isPending}>
            <Check /> {t("done")}
          </Button>
        )}
        {block && block.status !== "planned" && (
          <Button type="button" variant="outline" className="h-11" onClick={() => save.mutate("planned")} disabled={save.isPending}>
            <RotateCcw /> {t("restore")}
          </Button>
        )}
        {block && block.status !== "skipped" && (
          <Button
            type="button"
            variant="ghost"
            className="h-11 text-destructive"
            onClick={() => {
              onDelete(block);
              onClose();
            }}
          >
            <Trash2 /> {block.routine_id ? t("skipToday") : t("delete")}
          </Button>
        )}
      </div>
    </form>
  );
}
