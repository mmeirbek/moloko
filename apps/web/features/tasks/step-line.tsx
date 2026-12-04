"use client";

import { useTranslations } from "next-intl";
import { useId, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * The pieces of a step on the timeline, drawn after Claude Code's transcript (#130): a small
 * dot on a thin line, a bold label and a short monospace title on one line, and under it a
 * rounded box with what went IN and what came OUT — three lines with a fade until tapped.
 */

export type Tone = "done" | "failed" | "waiting" | "live" | "quiet" | "text";

const DOT: Record<Tone, string> = {
  done: "bg-grass",
  failed: "bg-destructive",
  waiting: "bg-amber-500",
  live: "bg-sky",
  quiet: "bg-muted-foreground/50",
  text: "bg-foreground/60",
};

/** The dot sits on the timeline's line (left 8 px), level with the first line of text. */
export function Dot({ tone, className }: { tone: Tone; className?: string }) {
  return <span aria-hidden className={cn("absolute top-[0.6rem] left-[5px] size-[7px] rounded-full ring-4 ring-background", DOT[tone], className)} />;
}

/** Three lines of the box at 20 px each: past that the box folds with a fade. */
const FOLD_LINES = 3;
const isLong = (text: string) => text.length > 240 || text.split("\n").length > FOLD_LINES;

function Row({ label, hint, text, failed }: { label: string; hint: string; text: string; failed?: boolean }) {
  return (
    <span className="flex min-w-0 gap-3">
      <span className="w-7 shrink-0 font-mono text-[11px] leading-5 text-muted-foreground select-none" title={hint}>
        {label}
      </span>
      <span className={cn("block min-w-0 flex-1 font-mono text-xs leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]", failed && "text-destructive")}>
        {text}
      </span>
    </span>
  );
}

/**
 * The step's box: IN (the command, the arguments, the assignment) and OUT (what came out).
 * Folded to three lines with a fade; a tap on the box opens it all, «Свернуть» folds it back.
 */
export function StepBox({ input, output, failed }: { input?: string | null; output?: string | null; failed?: boolean }) {
  const t = useTranslations("tasks.timeline");
  const [open, setOpen] = useState(false);
  const id = useId();
  const inText = input?.trim() ? input.trimEnd() : "";
  const outText = output?.trim() ? output.trimEnd() : "";
  if (!inText && !outText) return null;
  const long = isLong(inText) || isLong(outText) || (Boolean(inText) && Boolean(outText) && (inText + outText).split("\n").length > FOLD_LINES);
  const rows = (
    <>
      {inText && <Row label={t("in")} hint={t("inHint")} text={inText} />}
      {outText && (
        <>
          {inText && <span aria-hidden className="my-1.5 block border-t" />}
          <Row label={t("out")} hint={t("outHint")} text={outText} failed={failed} />
        </>
      )}
    </>
  );
  const box = "relative block w-full overflow-hidden rounded-lg border bg-step-box px-3 py-2 text-left text-foreground";
  if (!long) {
    return (
      <div className={box} data-testid="step-box">
        {rows}
      </div>
    );
  }
  if (!open) {
    return (
      <button
        type="button"
        aria-expanded={false}
        aria-controls={id}
        aria-label={t("openBox")}
        onClick={() => setOpen(true)}
        className={cn(box, "max-h-[4.75rem] cursor-pointer outline-none hover:border-foreground/25 focus-visible:ring-2 focus-visible:ring-ring")}
        data-testid="step-box"
      >
        {rows}
        <span aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-8 bg-gradient-to-t from-step-box" />
      </button>
    );
  }
  return (
    <div className="flex flex-col items-start gap-1">
      <div id={id} className={cn(box, "max-h-[60vh] overflow-y-auto")} data-testid="step-box" data-open="">
        {rows}
      </div>
      <button
        type="button"
        aria-expanded
        aria-controls={id}
        onClick={() => setOpen(false)}
        className="relative hit-area text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
      >
        {t("less")}
      </button>
    </div>
  );
}

/**
 * One step: its dot, «**Label** title» on one line, then (if any) its box. `box` is shown at
 * once; `hidden` (a read's content, a model turn's prompt) only after a tap on the line.
 */
export function StepLine({
  tone,
  label,
  title,
  suffix,
  box,
  hidden,
  colon = false,
  live = false,
  testId,
}: {
  tone: Tone;
  label?: ReactNode;
  title?: ReactNode;
  suffix?: ReactNode;
  box?: ReactNode;
  hidden?: ReactNode;
  /** «Кодер: …» — a helper agent's line, as Claude Code's «Agent: …». */
  colon?: boolean;
  live?: boolean;
  testId?: string;
}) {
  const [open, setOpen] = useState(false);
  const panel = useId();
  const head = (
    <>
      {label && (
        <span className="shrink-0 font-semibold">
          {label}
          {colon && ":"}
        </span>
      )}
      {title && (
        <span className={cn("min-w-0 font-mono text-[13px]", open ? "break-words" : "truncate", live && "thinking-shimmer")}>{title}</span>
      )}
      {suffix && <span className={cn("shrink-0 text-xs", tone === "failed" ? "text-destructive" : "text-muted-foreground")}>{suffix}</span>}
    </>
  );
  const row = "flex min-h-8 w-full min-w-0 items-baseline gap-2 py-1 text-sm pointer-coarse:min-h-10";
  return (
    <li className="relative flex flex-col gap-1.5 pb-3 pl-6" data-testid={testId}>
      <Dot tone={tone} />
      {hidden ? (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panel}
          onClick={() => setOpen((v) => !v)}
          className={cn(row, "rounded-md pr-2 text-left outline-none hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring")}
        >
          {head}
        </button>
      ) : (
        <div className={row}>{head}</div>
      )}
      {box}
      {open && hidden && (
        <div id={panel} className="flex flex-col gap-1.5">
          {hidden}
        </div>
      )}
    </li>
  );
}

/** A grey status line between steps («● Думал 2 с», «● Работает: …»), no box. A tap opens
 *  `hidden` when there is one. */
export function StatusLine({
  tone = "quiet",
  children,
  hidden,
  testId,
}: {
  tone?: Tone;
  children: ReactNode;
  hidden?: ReactNode;
  testId?: string;
}) {
  const [open, setOpen] = useState(false);
  const panel = useId();
  const text = "flex min-h-7 w-full min-w-0 items-center gap-1.5 py-0.5 text-left text-xs text-muted-foreground pointer-coarse:min-h-10";
  const dot = <span aria-hidden className={cn("size-[7px] shrink-0 rounded-full", DOT[tone])} />;
  return (
    <li className="relative flex flex-col gap-1.5 pb-2 pl-6" data-testid={testId}>
      {hidden ? (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panel}
          onClick={() => setOpen((v) => !v)}
          className={cn(text, "rounded-md outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring")}
        >
          {dot}
          <span className="min-w-0 truncate">{children}</span>
        </button>
      ) : (
        <div className={text}>
          {dot}
          <span className="min-w-0 truncate">{children}</span>
        </div>
      )}
      {open && hidden && (
        <div id={panel} className="flex flex-col gap-1.5">
          {hidden}
        </div>
      )}
    </li>
  );
}
