"use client";

import type { PlannerHabit, PlannerHabitDay, PlannerHabitIcon } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Flame, Minus, Plus, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { createHabit, deleteHabit, plannerKeys, updateHabit } from "@/lib/api/planner";
import { cn } from "@/lib/utils";

import { HABIT_ICON_ORDER, HABIT_ICONS } from "./categories";

const SUGGESTED: { title: "sleep" | "water" | "sport" | "reading" | "chess" | "tiktok"; icon: PlannerHabitIcon; target: number }[] = [
  { title: "sleep", icon: "sleep", target: 1 },
  { title: "water", icon: "water", target: 8 },
  { title: "sport", icon: "sport", target: 1 },
  { title: "reading", icon: "reading", target: 1 },
  { title: "chess", icon: "chess", target: 1 },
  { title: "tiktok", icon: "tiktok", target: 1 },
];

/** A progress ring (Loop / Apple-rings look), static: no animation loop. */
function Ring({ value, target, className }: { value: number; target: number; className: string }) {
  const r = 20;
  const c = 2 * Math.PI * r;
  const part = Math.min(1, value / target);
  return (
    <svg viewBox="0 0 48 48" className={cn("absolute inset-0 size-full -rotate-90", className)} aria-hidden>
      <circle cx="24" cy="24" r={r} fill="none" stroke="currentColor" strokeOpacity={0.15} strokeWidth="4" />
      {part > 0 && (
        <circle cx="24" cy="24" r={r} fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeDasharray={`${c * part} ${c}`} />
      )}
    </svg>
  );
}

export function HabitsRow({
  habits,
  days,
  canCheck,
  onCheck,
}: {
  habits: PlannerHabit[];
  days: PlannerHabitDay[];
  canCheck: boolean;
  onCheck: (habit: PlannerHabit, count: number) => void;
}) {
  const t = useTranslations("planner");
  const [editing, setEditing] = useState<PlannerHabit | "new" | null>(null);
  const [manage, setManage] = useState(false);
  const byId = new Map(days.map((d) => [d.habit_id, d]));
  const met = habits.filter((h) => (byId.get(h.id)?.count ?? 0) >= h.target).length;

  return (
    <section aria-labelledby="planner-habits" className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2 id="planner-habits" className="text-sm font-semibold">
          {t("habits")}{" "}
          {habits.length > 0 && (
            <span className="font-normal text-muted-foreground">
              {t("habitsMet", { met, total: habits.length })}
            </span>
          )}
        </h2>
        {habits.length > 0 && (
          <Button size="sm" variant="ghost" onClick={() => setManage(!manage)} aria-pressed={manage}>
            {manage ? t("doneEditing") : t("edit")}
          </Button>
        )}
      </div>
      <ul className="grid grid-cols-4 gap-2 sm:grid-cols-7">
        {habits.map((h) => {
          const state = byId.get(h.id);
          const count = state?.count ?? 0;
          const done = count >= h.target;
          const { icon: Icon, ring } = HABIT_ICONS[h.icon];
          return (
            <li key={h.id}>
              <button
                type="button"
                disabled={!manage && !canCheck}
                onClick={() => (manage ? setEditing(h) : onCheck(h, done ? 0 : count + 1))}
                aria-label={manage ? t("editHabit", { title: h.title }) : t("habitLabel", { title: h.title, count, target: h.target })}
                aria-pressed={manage ? undefined : done}
                className={cn(
                  "flex w-full flex-col items-center gap-1 rounded-2xl px-1 py-2 outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60",
                  done ? "bg-card pixel-frame" : "hover:bg-accent",
                  manage && "border border-dashed border-input",
                )}
                data-testid="planner-habit"
              >
                <span className={cn("relative flex size-12 items-center justify-center", ring)}>
                  <Ring value={count} target={h.target} className={ring} />
                  <span className={cn("flex size-8 items-center justify-center rounded-full", done ? "bg-current" : "")}>
                    <Icon className={cn("size-[18px]", done ? "text-background" : "")} />
                  </span>
                </span>
                <span className="line-clamp-2 w-full text-center text-xs leading-tight font-medium break-words">{h.title}</span>
                <span className="flex h-4 items-center gap-0.5 text-[11px] text-muted-foreground tabular-nums">
                  {h.target > 1 && !done ? (
                    `${count}/${h.target}`
                  ) : state && state.streak > 0 ? (
                    <>
                      <Flame className="size-3 text-orange-500" />
                      {state.streak}
                    </>
                  ) : null}
                </span>
              </button>
            </li>
          );
        })}
        <li>
          <button
            type="button"
            onClick={() => setEditing("new")}
            className="flex w-full flex-col items-center gap-1 rounded-2xl px-1 py-2 text-muted-foreground outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="flex size-12 items-center justify-center rounded-full border-2 border-dashed border-input">
              <Plus className="size-5" />
            </span>
            <span className="text-xs">{t("addHabit")}</span>
          </button>
        </li>
      </ul>
      <HabitDialog habit={editing} taken={habits.map((h) => h.title)} onClose={() => setEditing(null)} />
    </section>
  );
}

function HabitDialog({ habit, taken, onClose }: { habit: PlannerHabit | "new" | null; taken: string[]; onClose: () => void }) {
  const titleId = useId();
  return (
    <Dialog open={habit !== null} onClose={onClose} labelledBy={titleId} data-testid="planner-habit-dialog">
      {habit && <HabitForm key={habit === "new" ? "new" : habit.id} habit={habit === "new" ? null : habit} taken={taken} titleId={titleId} onClose={onClose} />}
    </Dialog>
  );
}

function HabitForm({ habit, taken, titleId, onClose }: { habit: PlannerHabit | null; taken: string[]; titleId: string; onClose: () => void }) {
  const t = useTranslations("planner");
  const uid = useId();
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(habit?.title ?? "");
  const [icon, setIcon] = useState<PlannerHabitIcon>(habit?.icon ?? "other");
  const [target, setTarget] = useState(habit?.target ?? 1);
  const done = () => {
    void queryClient.invalidateQueries({ queryKey: plannerKeys.all });
    onClose();
  };
  const save = useMutation({
    mutationFn: (extra: { archived?: boolean } = {}) =>
      habit ? updateHabit(habit.id, { title: title.trim(), icon, target, ...extra }) : createHabit({ title: title.trim(), icon, target }),
    onSuccess: done,
  });
  const remove = useMutation({ mutationFn: () => deleteHabit(habit!.id), onSuccess: done });
  const suggestions = SUGGESTED.filter((s) => !taken.includes(t(`habitSuggest.${s.title}`)));

  function submit(e: FormEvent) {
    e.preventDefault();
    if (title.trim()) save.mutate({});
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4 p-5">
      <div className="flex items-start justify-between gap-3">
        <h2 id={titleId} className="text-lg font-semibold">
          {habit ? t("editHabitTitle") : t("newHabit")}
        </h2>
        <Button type="button" variant="ghost" size="icon" onClick={onClose} aria-label={t("close")}>
          <X />
        </Button>
      </div>
      {!habit && suggestions.length > 0 && (
        <div className="flex flex-wrap gap-1.5" aria-label={t("suggestions")}>
          {suggestions.map((s) => {
            const Icon = HABIT_ICONS[s.icon].icon;
            return (
              <button
                key={s.title}
                type="button"
                onClick={() => {
                  setTitle(t(`habitSuggest.${s.title}`));
                  setIcon(s.icon);
                  setTarget(s.target);
                }}
                className="flex h-9 items-center gap-1.5 rounded-full bg-muted px-3 text-sm outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
              >
                <Icon className={cn("size-4", HABIT_ICONS[s.icon].ring)} />
                {t(`habitSuggest.${s.title}`)}
              </button>
            );
          })}
        </div>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("habitName")}</Label>
        <Input id={`${uid}-title`} value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} className="h-11 text-base" required />
      </div>
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium">{t("icon")}</legend>
        <div className="grid grid-cols-5 gap-1.5">
          {HABIT_ICON_ORDER.map((i) => {
            const { icon: Icon, ring } = HABIT_ICONS[i];
            return (
              <button
                key={i}
                type="button"
                aria-pressed={icon === i}
                aria-label={t(`habitIcon.${i}`)}
                onClick={() => setIcon(i)}
                className={cn(
                  "flex h-11 items-center justify-center rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  icon === i ? "bg-card pixel-frame" : "bg-muted hover:bg-accent",
                )}
              >
                <Icon className={cn("size-5", ring)} />
              </button>
            );
          })}
        </div>
      </fieldset>
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium" id={`${uid}-target`}>
          {t("target")}
        </span>
        <div className="flex items-center gap-2" role="group" aria-labelledby={`${uid}-target`}>
          <Button type="button" variant="outline" size="icon" onClick={() => setTarget(Math.max(1, target - 1))} aria-label={t("less")}>
            <Minus />
          </Button>
          <span className="w-16 text-center text-sm tabular-nums" aria-live="polite">
            {t("perDay", { n: target })}
          </span>
          <Button type="button" variant="outline" size="icon" onClick={() => setTarget(Math.min(20, target + 1))} aria-label={t("more")}>
            <Plus />
          </Button>
        </div>
      </div>
      {(save.error ?? remove.error) && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error ?? remove.error).message}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" className="h-11 flex-1 sm:flex-none" disabled={!title.trim() || save.isPending}>
          {habit ? t("save") : t("add")}
        </Button>
        {habit && (
          <>
            <Button type="button" variant="outline" className="h-11" onClick={() => save.mutate({ archived: true })}>
              {t("archive")}
            </Button>
            <Button
              type="button"
              variant="ghost"
              className="h-11 text-destructive"
              onClick={async () => {
                const yes = await confirm({
                  title: t("deleteHabit", { title: habit.title }),
                  description: t("deleteHabitHint"),
                  confirmLabel: t("delete"),
                  destructive: true,
                });
                if (yes) remove.mutate();
              }}
            >
              {t("delete")}
            </Button>
          </>
        )}
      </div>
    </form>
  );
}
