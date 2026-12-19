"use client";

import type { MistakeGroupOut, OpeningOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useMemo, useState } from "react";

import { Check } from "@/components/icons";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import {
  coachKeys,
  getCoach,
  getLessonProgress,
  getMistakeGroups,
  getMyOpenings,
  setCoachPrefs,
} from "@/lib/api/chess-coach";
import { cn } from "@/lib/utils";

import { moveNumber } from "../chess-logic";
import type { Lesson, LessonCategory } from "./lesson-engine";
import { LessonPlayer } from "./lesson-player";
import { LESSONS } from "./lessons";
import { openingName } from "../openings";
import { mistakeLessons, openingLessons } from "./mine-lessons";

const SECTIONS: LessonCategory[] = ["mine", "tactics", "endgame", "opening"];
const TAGS = new Set(["hung_piece", "missed_mate", "missed_win_material", "allowed_tactic", "time_trouble"]);

function useMineLessons(groups: MistakeGroupOut[] | undefined, openings: OpeningOut[] | undefined): Lesson[] {
  const t = useTranslations("chess.teacher.lessons.mine");
  const tc = useTranslations("chess");
  const format = useFormatter();
  const locale = useLocale();
  return useMemo(() => {
    const groupName = (g: MistakeGroupOut) =>
      TAGS.has(g.key) ? tc(`tags.${g.key}` as "tags.hung_piece") : tc(`phase.${g.key.replace("phase_", "")}` as "phase.opening");
    const mistakes = mistakeLessons(groups ?? [], {
      title: (g) => t("title", { name: groupName(g) }),
      summary: (g) => t("summary", { count: g.count }),
      intro: (g) => t("intro", { name: groupName(g), count: g.count }),
      task: (p) =>
        t("task", {
          opponent: p.opponent,
          date: format.dateTime(new Date(p.played_at), { dateStyle: "medium" }),
          move: `${moveNumber(p.ply)} ${p.played_san}`,
          before: Math.round(p.win_before),
          after: Math.round(p.win_after),
        }),
      hint: (_p, from) => t("hint", { square: from }),
      success: (p) => t("success", { best: p.best_san }),
      line: () => t("line"),
    });
    const mine = openingLessons(openings ?? [], {
      title: (o) => t("openingTitle", { name: openingName(o.name, locale) }),
      summary: (o) => t("openingSummary", { games: o.games, score: o.score, color: tc(`color.${o.my_color}`) }),
      end: (o) => t("openingEnd", { name: openingName(o.name, locale), games: o.games, score: o.score }),
    });
    return [...mistakes, ...mine];
  }, [groups, openings, t, tc, format, locale]);
}

/** «Уроки»: built-in lessons and lessons from the owner's own games. */
export function LessonsView() {
  const t = useTranslations("chess.teacher.lessons");
  const queryClient = useQueryClient();
  const progress = useQuery({ queryKey: coachKeys.progress, queryFn: ({ signal }) => getLessonProgress(signal) });
  const mistakes = useQuery({ queryKey: coachKeys.mistakes, queryFn: ({ signal }) => getMistakeGroups(signal) });
  const openings = useQuery({ queryKey: coachKeys.openings, queryFn: ({ signal }) => getMyOpenings(signal) });
  const overview = useQuery({ queryKey: coachKeys.overview, queryFn: ({ signal }) => getCoach(signal) });
  const remember = useMutation({
    mutationFn: (on: boolean) => setCoachPrefs({ remember: on }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: coachKeys.overview }),
  });
  const mine = useMineLessons(mistakes.data, openings.data);
  const [open, setOpen] = useState<string | null>(null);

  const all = [...mine, ...LESSONS];
  const done = new Map((progress.data ?? []).map((p) => [p.lesson_id, p]));
  const titleOf = (l: Lesson) => l.title ?? t(`items.${l.id}.title` as "items.tactics-fork.title");
  const summaryOf = (l: Lesson) => l.summary ?? t(`items.${l.id}.summary` as "items.tactics-fork.summary");

  const current = all.find((l) => l.id === open);
  if (current) {
    const saved = done.get(current.id);
    return (
      <LessonPlayer
        key={current.id}
        lesson={current}
        title={titleOf(current)}
        startAt={saved && !saved.completed_at ? saved.step : 0}
        onClose={() => setOpen(null)}
      />
    );
  }
  if (progress.isPending) return <LoadingState />;
  if (progress.error) return <ErrorState error={progress.error} onRetry={() => void progress.refetch()} />;

  return (
    <div className="flex flex-col gap-6" data-testid="lessons">
      {SECTIONS.map((section) => {
        const lessons = all.filter((l) => l.category === section);
        return (
          <section key={section} className="flex flex-col gap-2" aria-labelledby={`lessons-${section}`}>
            <h2 id={`lessons-${section}`} className="text-lg font-semibold">
              {t(`sections.${section}`)}
            </h2>
            {section === "mine" && (
              <>
                {overview.data && (
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      className="mt-0.5 size-4"
                      checked={overview.data.prefs.remember}
                      disabled={remember.isPending}
                      onChange={(e) => remember.mutate(e.target.checked)}
                      data-testid="remember-weaknesses"
                    />
                    <span>
                      {t("remember")}
                      <span className="block text-xs text-muted-foreground">{t("rememberHint")}</span>
                    </span>
                  </label>
                )}
                {mistakes.isPending || openings.isPending ? (
                  <LoadingState rows={2} />
                ) : lessons.length === 0 ? (
                  <p className="rounded-xl border p-3 text-sm text-muted-foreground">{t("mineEmpty")}</p>
                ) : null}
              </>
            )}
            {lessons.length > 0 && (
              <ul className="grid gap-2 sm:grid-cols-2">
                {lessons.map((l) => {
                  const p = done.get(l.id);
                  return (
                    <li key={l.id}>
                      <button
                        type="button"
                        onClick={() => setOpen(l.id)}
                        className="flex w-full items-start gap-3 rounded-xl bg-surface p-3 text-left transition-colors pixel-frame hover:bg-accent"
                        data-testid="lesson-card"
                      >
                        <span
                          className={cn(
                            "mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full text-xs",
                            p?.completed_at ? "bg-emerald-600 text-white" : "bg-muted text-muted-foreground",
                          )}
                          aria-hidden
                        >
                          {p?.completed_at ? <Check className="size-3.5" /> : l.steps.length}
                        </span>
                        <span className="flex min-w-0 flex-col">
                          <span className="font-medium">{titleOf(l)}</span>
                          <span className="text-sm text-muted-foreground">{summaryOf(l)}</span>
                          <span className="mt-1 text-xs text-muted-foreground">
                            {p?.completed_at ? t("done") : p && p.step > 0 ? t("stepOf", { step: p.step + 1, total: l.steps.length }) : t("new")}
                          </span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}
