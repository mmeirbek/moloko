"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { GraduationCap } from "@/components/icons";
import { useErrorMessage } from "@/features/auth/use-error-message";
import type { CoachDone } from "@/lib/api/chess-coach";
import { cn } from "@/lib/utils";

export type Verdict = "best" | "good" | "inaccuracy" | "mistake" | "blunder";

export const VERDICT_MARK: Record<Verdict, string> = {
  best: "★",
  good: "✓",
  inaccuracy: "?!",
  mistake: "?",
  blunder: "??",
};

export const VERDICT_TONE: Record<Verdict, string> = {
  best: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  good: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-300",
  inaccuracy: "bg-yellow-100 text-yellow-800 dark:bg-yellow-950 dark:text-yellow-300",
  mistake: "bg-orange-100 text-orange-800 dark:bg-orange-950 dark:text-orange-300",
  blunder: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300",
};

export function VerdictBadge({ verdict, className }: { verdict: Verdict; className?: string }) {
  const t = useTranslations("chess.teacher.verdict");
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-semibold", VERDICT_TONE[verdict], className)}
      data-testid="verdict"
    >
      <span aria-hidden>{VERDICT_MARK[verdict]}</span>
      {t(verdict)}
    </span>
  );
}

/** The board on the left (top on a phone), the teacher on the right (below on a phone). */
export function TeacherLayout({ board, panel }: { board: ReactNode; panel: ReactNode }) {
  return (
    <div className="grid gap-4 md:grid-cols-[minmax(0,480px)_minmax(0,1fr)] md:items-start">
      <div className="flex flex-col gap-2">{board}</div>
      <div className="flex min-w-0 flex-col gap-3">{panel}</div>
    </div>
  );
}

/** The owner's chances as a thin bar (the engine's number, not the model's). */
export function ChancesBar({ win }: { win: number | null | undefined }) {
  const t = useTranslations("chess.teacher");
  if (win == null) return null;
  const pct = Math.max(0, Math.min(100, win));
  return (
    <div className="flex w-full max-w-[480px] items-center gap-2 text-xs text-muted-foreground" data-testid="chances">
      <div
        className="h-2 flex-1 overflow-hidden rounded-full bg-zinc-800 dark:bg-zinc-700"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
        aria-label={t("chances", { win: Math.round(pct) })}
      >
        <div className="h-full bg-zinc-100" style={{ width: `${pct}%` }} />
      </div>
      <span className="shrink-0 whitespace-nowrap text-right">{t("chances", { win: Math.round(pct) })}</span>
    </div>
  );
}

/** What the teacher says: streamed checked sentences, or stored words. */
export function TeacherBubble({
  title,
  sentences,
  streaming = false,
  done,
  error,
  children,
  testId = "teacher-bubble",
  id,
}: {
  title?: ReactNode;
  sentences: string[];
  streaming?: boolean;
  done?: Pick<CoachDone, "kind" | "removed" | "model"> | null;
  error?: unknown;
  children?: ReactNode;
  testId?: string;
  id?: string;
}) {
  const t = useTranslations("chess.teacher");
  const toMessage = useErrorMessage();
  return (
    <section
      id={id}
      className="flex scroll-mt-4 flex-col gap-2 rounded-xl bg-surface p-3 pixel-frame"
      aria-live="polite"
      aria-busy={streaming}
      data-testid={testId}
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
          <GraduationCap className="size-4" />
        </span>
        <span className="min-w-0 flex-1">{title ?? t("name")}</span>
      </div>
      {sentences.length > 0 ? (
        <p className="text-[15px] leading-relaxed">{sentences.join(" ")}</p>
      ) : streaming ? (
        <p className="text-sm text-muted-foreground">{t("thinking")}</p>
      ) : null}
      {streaming && sentences.length > 0 && <p className="text-xs text-muted-foreground">{t("writing")}</p>}
      {error != null && <p className="text-sm text-red-600 dark:text-red-400">{toMessage(error).message}</p>}
      {done && !streaming && (
        <p className="text-xs text-muted-foreground" data-testid="teacher-source">
          {done.kind === "template"
            ? t("source.template")
            : done.kind === "model_cut"
              ? t("source.model_cut", { count: done.removed })
              : t("source.model")}
        </p>
      )}
      {children}
    </section>
  );
}
