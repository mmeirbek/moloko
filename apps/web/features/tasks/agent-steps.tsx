"use client";

import type { EventOut, ToolCallOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { Thinking } from "@/components/ui/thinking";
import { MarkdownBody } from "@/features/chat/markdown";
import { taskEvents, taskKeys, taskTurns } from "@/lib/api/agents";
import { taskToolCalls, toolingKeys } from "@/lib/api/tooling";
import { cn } from "@/lib/utils";

import { buildItems, CHECKS, FAILED, firstLine, outputPreview, RUNNING, stepLabel, toolName, turnSeconds, type StepItem } from "./step-items";
import { commandOutcome } from "./step-words";

export { groupReads, outputPreview, stepLabel } from "./step-items";

/**
 * What the agent did, in the chat's timeline — like Claude Code: a thin line with a dot per step,
 * every step one quiet line («Думал 2 с», «**Терминал** Тесты»), a tap opens what went in and
 * what came out. While the task runs, the last line says it is working.
 */

type Tone = "done" | "failed" | "waiting" | "live" | "quiet" | "text";

const DOT: Record<Tone, string> = {
  done: "bg-grass",
  failed: "bg-destructive",
  waiting: "bg-amber-500",
  live: "bg-sky",
  quiet: "bg-muted-foreground/50",
  text: "bg-foreground/70",
};

const DOT_CLASS = "absolute top-[0.9rem] left-[5px] size-[7px] rounded-full ring-4 ring-background";

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [active]);
  return now;
}

/** A long text is clipped with a fade until «show all». */
const isLong = (text: string) => text.length > 700 || text.split("\n").length > 10;

/** Monospace text in the step box: clipped with a fade, «Показать всё» opens it (then it scrolls). */
function Clipped({ text, className }: { text: string; className?: string }) {
  const t = useTranslations("tasks.timeline");
  const [all, setAll] = useState(false);
  const long = isLong(text);
  return (
    <div className="min-w-0 flex-1">
      <div className={cn("relative", long && !all && "max-h-40 overflow-hidden", all && "max-h-[60vh] overflow-auto")}>
        <pre className={cn("font-mono text-xs leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]", className)}>{text}</pre>
        {long && !all && <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-12 bg-gradient-to-t from-step-box" />}
      </div>
      {long && (
        <button
          type="button"
          className="relative hit-area mt-1 text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
          aria-expanded={all}
          onClick={() => setAll((v) => !v)}
        >
          {all ? t("less") : t("more")}
        </button>
      )}
    </div>
  );
}

/** Claude Code's step box: IN — what the step got (the command, the arguments), OUT — what came out. */
export function StepBox({ input, output, failed }: { input?: string | null; output?: string | null; failed?: boolean }) {
  const t = useTranslations("tasks.timeline");
  if (!input && !output) return null;
  return (
    <div className="overflow-hidden rounded-md border bg-step-box text-foreground" data-testid="step-box">
      {input ? (
        <div className="flex gap-3 px-3 py-2">
          <span className="w-8 shrink-0 pt-0.5 font-mono text-[11px] text-muted-foreground" title={t("inHint")}>
            {t("in")}
          </span>
          <Clipped text={input} />
        </div>
      ) : null}
      {output ? (
        <div className={cn("flex gap-3 px-3 py-2", input && "border-t")}>
          <span className="w-8 shrink-0 pt-0.5 font-mono text-[11px] text-muted-foreground" title={t("outHint")}>
            {t("out")}
          </span>
          <Clipped text={output} className={failed ? "text-destructive" : undefined} />
        </div>
      ) : null}
    </div>
  );
}

/** One line on the timeline: its dot, a bold name and a quiet description; a tap opens the rest. */
export function StepLine({
  tone,
  name,
  description,
  suffix,
  children,
  testId,
  live = false,
}: {
  tone: Tone;
  name?: ReactNode;
  description?: ReactNode;
  suffix?: ReactNode;
  children?: ReactNode;
  testId?: string;
  live?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const panel = useId();
  const expandable = Boolean(children);
  const head = (
    <>
      {name && <span className="shrink-0 font-semibold">{name}</span>}
      {description && (
        <span className={cn("min-w-0 text-muted-foreground", open ? "break-words" : "truncate", live && "thinking-shimmer")}>{description}</span>
      )}
      {suffix && <span className={cn("shrink-0 text-xs", tone === "failed" ? "text-destructive" : "text-muted-foreground")}>{suffix}</span>}
    </>
  );
  return (
    <li className="relative pl-6" data-testid={testId}>
      <span aria-hidden className={cn(DOT_CLASS, DOT[tone])} />
      {expandable ? (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panel}
          onClick={() => setOpen((v) => !v)}
          className="flex min-h-9 w-full min-w-0 items-baseline gap-2 rounded-md py-1.5 pr-2 text-left text-sm outline-none hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-11"
        >
          {head}
        </button>
      ) : (
        <div className="flex min-h-9 min-w-0 items-baseline gap-2 py-1.5 pr-2 text-sm pointer-coarse:min-h-11">{head}</div>
      )}
      {open && children && (
        <div id={panel} className="flex flex-col gap-2 pr-1 pb-2 text-sm">
          {children}
        </div>
      )}
    </li>
  );
}

/** The agent's own words between actions: said in full like a line of the chat; a long one folds. */
function TextLine({ text }: { text: string }) {
  const t = useTranslations("tasks.timeline");
  const [all, setAll] = useState(false);
  const long = text.length > 420 || text.split("\n").length > 6;
  return (
    <li className="relative pl-6" data-testid="step-thought">
      <span aria-hidden className={cn(DOT_CLASS, DOT.text)} />
      <div className={cn("py-1.5 text-sm leading-relaxed", long && !all && "line-clamp-4")}>
        <MarkdownBody text={text} />
      </div>
      {long && (
        <button type="button" className="relative hit-area mb-1 text-xs text-muted-foreground hover:text-foreground" aria-expanded={all} onClick={() => setAll((v) => !v)}>
          {all ? t("less") : t("more")}
        </button>
      )}
    </li>
  );
}

const callInput = (call: ToolCallOut) =>
  call.tool_name === "terminal_run" && typeof call.args.command === "string" ? call.args.command : JSON.stringify(call.args, null, 2);

/** The timeline of steps for an already-built list (also used for a task's parts). */
export function StepTimeline({
  items,
  running,
  queued,
  since,
  children,
}: {
  items: StepItem[];
  running: boolean;
  queued?: boolean;
  since?: string;
  children?: ReactNode;
}) {
  const t = useTranslations("tasks.agentSteps");
  const tl = useTranslations("tasks.timeline");
  const tt = useTranslations("tasks.turns");
  const tStatus = useTranslations("tools.calls.status");
  const format = useFormatter();
  const now = useNow(running);

  /** A command's result in words: tests passed / failed, or success / the error code. */
  const commandPreview = (out: string | null, key: string): string => {
    const o = commandOutcome(out);
    if (o.failed !== undefined || o.passed !== undefined) {
      return o.failed ? t("testsFailed", { failed: o.failed, passed: o.passed ?? 0 }) : t("testsPassed", { passed: o.passed ?? 0 });
    }
    if (o.code === null || !CHECKS.has(key)) return "";
    if (o.code === 0) return t("succeeded");
    return t("failedCode", { code: o.code });
  };
  const busyTool = items.some((i) => i.kind === "tool" && RUNNING.has(i.call.status));

  const line = (item: StepItem) => {
    switch (item.kind) {
      case "owner":
        // The owner's note in the middle of the work: their bubble, on the right as in the chat.
        return (
          <li key={item.id} className="relative flex justify-end bg-background py-2">
            <p
              className="max-w-[85%] rounded-2xl bg-muted px-4 py-2.5 text-sm whitespace-pre-wrap break-words"
              aria-label={t("ownerLabel")}
              data-testid="owner-note"
            >
              {item.text}
            </p>
          </li>
        );
      case "thought":
        return <TextLine key={item.id} text={item.text} />;
      case "turn": {
        const turn = item.turn;
        const seconds = turnSeconds(turn);
        const tokens = Number(turn.usage?.input_tokens ?? 0) + Number(turn.usage?.output_tokens ?? 0);
        const meta = [
          turn.model,
          tokens > 0 ? tt("tokens", { count: format.number(tokens) }) : null,
          turn.cost_usd ? `$${format.number(turn.cost_usd, { maximumFractionDigits: 4 })}` : null,
        ]
          .filter(Boolean)
          .join(" · ");
        const input = turn.input
          .map((m) => String(m.text ?? ""))
          .filter((x) => x.trim())
          .join("\n\n");
        const failed = turn.status === "failed";
        return (
          <StepLine
            key={item.id}
            tone={failed ? "failed" : "quiet"}
            description={seconds != null ? tl("thoughtFor", { seconds: format.number(seconds) }) : tl("thought")}
            suffix={failed ? (turn.error_code ?? tt("status.failed")) : turn.status === "interrupted" ? tt("status.interrupted") : undefined}
            testId="step-turn"
          >
            {meta && <p className="text-xs break-all text-muted-foreground">{meta}</p>}
            <StepBox input={input} output={turn.output} />
          </StepLine>
        );
      }
      case "plan":
        return (
          <StepLine
            key={item.id}
            tone="done"
            name={tl("plan")}
            description={item.mode === "direct" ? t("planDirect") : t("plan", { count: item.parts.length, summary: firstLine(item.summary, 80) })}
            testId="step-plan"
          >
            {item.parts.length > 0 || item.spec ? (
              <div className="rounded-md border bg-step-box px-3 py-2">
                <ul className="flex flex-col gap-0.5">
                  {item.parts.map((part, i) => (
                    <li key={i}>
                      {part.title}
                      {part.agent && <span className="text-muted-foreground"> → {part.agent}</span>}
                    </li>
                  ))}
                </ul>
                {item.spec && (
                  <div className="mt-2 flex flex-col gap-1 border-l pl-3" data-testid="plan-spec">
                    <p className="font-medium">{t("specGoal", { goal: item.spec.goal })}</p>
                    <p className="text-muted-foreground">{t("specAcceptance")}</p>
                    <ol className="list-decimal pl-5">
                      {item.spec.acceptance.map((a, i) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ol>
                    {item.spec.out_of_scope.length > 0 && <p className="text-muted-foreground">{t("specOut", { items: item.spec.out_of_scope.join("; ") })}</p>}
                  </div>
                )}
              </div>
            ) : undefined}
          </StepLine>
        );
      case "codex":
        return (
          <StepLine
            key={item.id}
            tone={item.ok ? "done" : "failed"}
            name={item.cli === "claudeCode" ? "Claude Code" : "Codex"}
            description={firstLine(item.title, 160)}
            suffix={item.what === "command" && item.exitCode !== null && item.exitCode !== 0 ? t("failedCode", { code: item.exitCode }) : undefined}
            testId="step-codex"
          >
            <StepBox input={item.title} output={item.detail} failed={!item.ok} />
          </StepLine>
        );
      case "group": {
        const names = item.calls.map((call) => {
          const p = stepLabel(call.tool_name, call.args).params;
          return p.file ?? p.path ?? p.host ?? p.query ?? "";
        });
        const list = [...new Set(names.filter(Boolean))];
        return (
          <StepLine
            key={item.id}
            tone="done"
            name={tl(`tool.${toolName(item.tool)}` as "tool.other")}
            description={t(`group.${item.tool}` as "group.fs_read", {
              count: item.calls.length,
              list: list.slice(0, 3).join(", ") + (list.length > 3 ? "…" : ""),
            })}
            testId="step-group"
          >
            <ul className="flex flex-col gap-0.5 rounded-md border bg-step-box px-3 py-2 text-xs">
              {item.calls.map((call) => {
                const l = stepLabel(call.tool_name, call.args);
                const preview = outputPreview(call.tool_name, call.result);
                return (
                  <li key={call.id} className="break-words">
                    {t(`done.${l.key}` as "done.other", l.params as { tool: string })}
                    {preview && <span className="text-muted-foreground"> ⎿ {preview}</span>}
                  </li>
                );
              })}
            </ul>
          </StepLine>
        );
      }
      case "tool": {
        const c = item.call;
        const label = stepLabel(c.tool_name, c.args);
        const command = c.tool_name === "terminal_run";
        const live = RUNNING.has(c.status);
        const failed = FAILED.has(c.status) || c.is_error;
        const waiting = c.status === "awaiting_approval" || c.status === "awaiting_agent";
        const seconds = live && c.started_at ? Math.max(0, Math.round((now - Date.parse(c.started_at)) / 1000)) : null;
        const suffix = live
          ? t("runningFor", { seconds: seconds ?? 0 })
          : waiting
            ? tStatus(c.status as "awaiting_approval")
            : command
              ? commandPreview(c.result, label.key) || (failed ? tl("error") : "")
              : failed
                ? c.decision_reason && c.decision !== "allow"
                  ? firstLine(c.decision_reason, 60)
                  : tl("error")
                : "";
        // Commands are named by what they are for («Тесты», «Скрипт python»); other steps say
        // what the agent does now, or did.
        const titleKey = command ? `cmd.${label.key}` : live || waiting || failed ? `tools.${label.key}` : `done.${label.key}`;
        return (
          <StepLine
            key={item.id}
            tone={live ? "live" : waiting ? "waiting" : failed ? "failed" : "done"}
            name={tl(`tool.${toolName(c.tool_name)}` as "tool.other")}
            description={t(titleKey as "tools.other", label.params as { tool: string })}
            suffix={suffix || undefined}
            live={live}
            testId="step-tool"
          >
            <StepBox input={callInput(c)} output={c.result} failed={failed} />
            <p className="text-xs text-muted-foreground">
              <span className="font-mono">{c.tool_name}</span> · {tStatus.has(c.status as "succeeded") ? tStatus(c.status as "succeeded") : c.status}
              {c.duration_ms !== null && ` · ${format.number(c.duration_ms / 1000, { maximumFractionDigits: 1 })} ${t("seconds")}`}
            </p>
          </StepLine>
        );
      }
    }
  };

  return (
    <ol
      aria-label={t("title")}
      className="relative flex flex-col before:absolute before:top-3 before:bottom-3 before:left-[8px] before:w-px before:bg-border"
      data-testid="agent-steps"
    >
      {items.map(line)}
      {children}
      {running && !busyTool && (
        <li className="relative pl-6" data-testid="step-live">
          <span aria-hidden className={cn(DOT_CLASS, DOT.live)} />
          <Thinking
            phases={queued ? [t("queued")] : [t("thinking"), t("pondering"), t("stillThinking")]}
            every={8}
            since={since}
            className="min-h-9 py-1.5 text-sky"
          />
        </li>
      )}
    </ol>
  );
}

/** The task's events, tool calls and turns, as the timeline's lines. */
export function useStepItems(taskId: string, status: string, given?: EventOut[], result?: string | null) {
  const calls = useQuery({
    queryKey: [...toolingKeys.taskCalls(taskId), status],
    queryFn: ({ signal }) => taskToolCalls(taskId, signal),
  });
  const fetched = useQuery({
    queryKey: taskKeys.events(taskId),
    queryFn: ({ signal }) => taskEvents(taskId, signal),
    enabled: given === undefined,
  });
  const turns = useQuery({ queryKey: [...taskKeys.turns(taskId), status], queryFn: ({ signal }) => taskTurns(taskId, signal) });
  const events = given ?? fetched.data;
  const items = useMemo(() => buildItems({ events, calls: calls.data, turns: turns.data, result }), [calls.data, events, turns.data, result]);
  return { items, since: events?.at(-1)?.timestamp };
}

/** A task's process in the chat: its steps on the timeline, then `children` (its parts). */
export function AgentSteps({
  taskId,
  status,
  events,
  result,
  children,
}: {
  taskId: string;
  status: string;
  /** The task's events when the caller has them already (otherwise fetched here). */
  events?: EventOut[];
  /** The final answer is shown below on its own: not repeated as a step. */
  result?: string | null;
  children?: ReactNode;
}) {
  const { items, since } = useStepItems(taskId, status, events, result);
  const running = status === "running" || status === "queued";
  if (items.length === 0 && !running && !children) return null;
  return (
    <StepTimeline items={items} running={running} queued={status === "queued"} since={since}>
      {children}
    </StepTimeline>
  );
}
