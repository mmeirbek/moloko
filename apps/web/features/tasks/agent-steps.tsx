"use client";

import type { EventOut, ToolCallOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { Fragment, useId, useMemo, useState, type ReactNode } from "react";

import { ChevronDown, ChevronRight } from "@/components/icons";
import { Thinking } from "@/components/ui/thinking";
import { MarkdownBody } from "@/features/chat/markdown";
import { taskEvents, taskKeys, taskTurns } from "@/lib/api/agents";
import { taskToolCalls, toolingKeys } from "@/lib/api/tooling";
import { useNow } from "@/lib/hooks";
import { cn } from "@/lib/utils";

import { boxOutput, buildItems, CHECKS, FAILED, firstLine, outputPreview, RUNNING, segmentItems, stepLabel, toolName, turnSeconds, type StepItem, type StepSegment } from "./step-items";
import { Dot, StatusLine, StepBox, StepLine } from "./step-line";
import { commandOutcome } from "./step-words";
import { DiffBox, isDiff, TerminalBox } from "./terminal-box";

export { groupReads, outputPreview, stepLabel } from "./step-items";

/**
 * What the agent did, in the conversation — drawn after Claude Code's transcript (#130): a dot
 * per step, «**Терминал** Тесты» on one line, the IN/OUT box under it, model turns and «working»
 * as grey status lines. Finished work folds into «N шагов»; running work stays open and live.
 */

/** Steps whose output is the file or the page rather than what the agent did: their box waits
 *  behind a tap on the line. The rest show their box at once. */
const QUIET = new Set([
  "fs_read",
  "fs_list",
  "fs_grep",
  "fs_glob",
  "github_read_file",
  "github_list_dir",
  "github_list_issues",
  "github_list_commits",
  "github_list_repos",
  "github_get_issue",
  "github_list_pulls",
  "github_get_pull",
  "web_search",
  "web_fetch",
  "knowledge_search",
  "work_search",
  "work_read",
  "agents_list",
  "browser_screenshot",
  "view_image",
]);

/** An fs_edit as a small diff: the removed text, then the new text. */
function editDiff(oldText: string, newText: string): string {
  const mark = (text: string, sign: string) => text.split("\n").map((line) => `${sign} ${line}`);
  return [...mark(oldText, "-"), ...mark(newText, "+")].join("\n");
}

function callInput(call: ToolCallOut): string {
  const a = call.args as Record<string, unknown>;
  if (call.tool_name === "terminal_run" && typeof a.command === "string") return a.command;
  if ((call.tool_name === "fs_write" || call.tool_name === "github_write_file") && typeof a.content === "string") return a.content;
  if (call.tool_name === "fs_edit" && typeof a.old_text === "string" && typeof a.new_text === "string") return editDiff(a.old_text, a.new_text);
  if ((call.tool_name === "agent_ask" || call.tool_name === "agent_tell") && typeof a.message === "string") return a.message;
  return JSON.stringify(a, null, 2);
}

type Phrase = (key: string, params: Record<string, string>) => string;

/** The short title after the bold label: the file, the place, the query — as Claude Code shows. */
function callTitle(call: ToolCallOut, phrase: Phrase): string {
  const label = stepLabel(call.tool_name, call.args);
  if (call.tool_name === "terminal_run") return phrase(`cmd.${label.key}`, label.params);
  if (call.tool_name.startsWith("github_") || label.key === "other") return phrase(`done.${label.key}`, label.params);
  const p = label.params;
  return p.file ?? p.path ?? p.query ?? p.host ?? p.title ?? p.agent ?? phrase(`done.${label.key}`, p);
}

/** The agent's own words between actions, in full like a line of the chat; a long one folds. */
function TextLine({ text }: { text: string }) {
  const t = useTranslations("tasks.timeline");
  const [all, setAll] = useState(false);
  const long = text.length > 420 || text.split("\n").length > 6;
  return (
    <li className="relative pb-3 pl-6" data-testid="step-thought">
      <Dot tone="text" />
      <div className={cn("text-sm leading-relaxed", long && !all && "line-clamp-4")}>
        <MarkdownBody text={text} />
      </div>
      {long && (
        <button type="button" className="relative hit-area text-xs text-muted-foreground hover:text-foreground" aria-expanded={all} onClick={() => setAll((v) => !v)}>
          {all ? t("less") : t("more")}
        </button>
      )}
    </li>
  );
}

/** How each kind of item is drawn. */
function useLine(now: number) {
  const t = useTranslations("tasks.agentSteps");
  const tl = useTranslations("tasks.timeline");
  const tt = useTranslations("tasks.turns");
  const tStatus = useTranslations("tools.calls.status");
  const format = useFormatter();
  const phrase: Phrase = (key, params) => (t.has(key as "title") ? t(key as "title", params) : key);

  /** A command's result in words: tests passed / failed, or success / the error code. */
  const commandSuffix = (out: string | null, key: string): string => {
    const o = commandOutcome(out);
    if (o.failed !== undefined || o.passed !== undefined) {
      return o.failed ? t("testsFailed", { failed: o.failed, passed: o.passed ?? 0 }) : t("testsPassed", { passed: o.passed ?? 0 });
    }
    if (o.code === null || !CHECKS.has(key)) return "";
    return o.code === 0 ? t("succeeded") : t("failedCode", { code: o.code });
  };

  return function draw(item: StepItem): ReactNode {
    switch (item.kind) {
      case "owner":
        // The owner's note in the middle of the work: their bubble, on the right as in the chat.
        return (
          <li key={item.id} className="flex justify-end py-2">
            <p className="max-w-[85%] rounded-2xl bg-muted px-4 py-2.5 text-sm whitespace-pre-wrap break-words" aria-label={t("ownerLabel")} data-testid="owner-note">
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
        const failed = turn.status === "failed";
        const words = [
          seconds != null ? tl("thoughtFor", { seconds: format.number(seconds) }) : tl("thought"),
          turn.model,
          tokens > 0 ? tt("tokens", { count: format.number(tokens) }) : null,
          turn.cost_usd ? `$${format.number(turn.cost_usd, { maximumFractionDigits: 4 })}` : null,
          failed ? (turn.error_code ?? tt("status.failed")) : turn.status === "interrupted" ? tt("status.interrupted") : null,
        ];
        const input = turn.input
          .map((m) => String(m.text ?? ""))
          .filter((x) => x.trim())
          .join("\n\n");
        return (
          <StatusLine key={item.id} tone={failed ? "failed" : "quiet"} hidden={<StepBox input={input} output={turn.output} />} testId="step-turn">
            {words.filter(Boolean).join(" · ")}
          </StatusLine>
        );
      }
      case "plan": {
        const lines = item.parts.map((p) => (p.agent ? `${p.title} → ${p.agent}` : p.title));
        if (item.spec) {
          lines.push("", t("specGoal", { goal: item.spec.goal }), t("specAcceptance"), ...item.spec.acceptance.map((a, i) => `${i + 1}. ${a}`));
          if (item.spec.out_of_scope.length > 0) lines.push(t("specOut", { items: item.spec.out_of_scope.join("; ") }));
        }
        return (
          <StepLine
            key={item.id}
            tone="done"
            label={tl("plan")}
            title={item.mode === "direct" ? t("planDirect") : firstLine(item.summary, 80) || undefined}
            suffix={item.parts.length > 0 ? tl("parts", { count: item.parts.length }) : undefined}
            box={lines.length > 0 ? <StepBox input={lines.join("\n")} /> : undefined}
            testId="step-plan"
          />
        );
      }
      case "codex": {
        const title = firstLine(item.title, 160);
        return (
          <StepLine
            key={item.id}
            tone={item.ok ? "done" : "failed"}
            label={item.cli === "claudeCode" ? "Claude Code" : "Codex"}
            title={title}
            suffix={item.what === "command" && item.exitCode !== null && item.exitCode !== 0 ? t("failedCode", { code: item.exitCode }) : undefined}
            box={
              item.what === "command" ? (
                <TerminalBox command={item.title} output={item.detail} failed={!item.ok} />
              ) : item.what === "files" && isDiff(item.detail) ? (
                <DiffBox diff={item.detail} />
              ) : (
                <StepBox input={item.title.trim() !== title ? item.title : null} output={item.detail} failed={!item.ok} />
              )
            }
            testId="step-codex"
          />
        );
      }
      case "group": {
        const names = [...new Set(item.calls.map((call) => callTitle(call, phrase)).filter(Boolean))];
        const list = item.calls
          .map((call) => {
            const preview = outputPreview(call.tool_name, call.result);
            return preview ? `${callTitle(call, phrase)}  ⎿ ${preview}` : callTitle(call, phrase);
          })
          .join("\n");
        return (
          <StepLine
            key={item.id}
            tone="done"
            label={tl(`tool.${toolName(item.tool)}` as "tool.other")}
            title={names.join(", ")}
            suffix={tl("times", { count: item.calls.length })}
            hidden={<StepBox output={list} />}
            testId="step-group"
          />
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
              ? commandSuffix(c.result, label.key) || (failed ? tl("error") : "")
              : failed
                ? c.decision_reason && c.decision !== "allow"
                  ? firstLine(c.decision_reason, 60)
                  : tl("error")
                : "";
        const quiet = QUIET.has(c.tool_name) && !failed && !waiting;
        const args = c.args as Record<string, unknown>;
        // A command as a small terminal, a file edit as a diff; the rest as IN / OUT.
        const box =
          command && typeof args.command === "string" ? (
            <TerminalBox command={args.command} output={boxOutput(c.tool_name, c.result)} failed={failed} />
          ) : c.tool_name === "fs_edit" && !failed && isDiff(callInput(c)) ? (
            <DiffBox diff={callInput(c)} />
          ) : (
            <StepBox input={quiet ? null : callInput(c)} output={boxOutput(c.tool_name, c.result)} failed={failed} />
          );
        return (
          <StepLine
            key={item.id}
            tone={live ? "live" : waiting ? "waiting" : failed ? "failed" : "done"}
            label={tl(`tool.${toolName(c.tool_name)}` as "tool.other")}
            title={callTitle(c, phrase)}
            suffix={suffix || undefined}
            live={live}
            box={quiet ? undefined : box}
            hidden={quiet && c.result ? box : undefined}
            testId="step-tool"
          />
        );
      }
    }
  };
}

/** «12 шагов · 1 мин · 1 ошибка» — a finished stretch of work, folded; a tap opens it. */
function SegmentFold({ segment, children }: { segment: StepSegment & { kind: "steps" }; children: ReactNode }) {
  const t = useTranslations("tasks.timeline");
  const [open, setOpen] = useState(false);
  const id = useId();
  const words = [
    t("steps", { count: segment.steps }),
    segment.seconds >= 60 ? t("minutes", { count: Math.round(segment.seconds / 60) }) : segment.seconds > 0 ? t("seconds", { count: segment.seconds }) : null,
    segment.failed > 0 ? t("errors", { count: segment.failed }) : null,
  ].filter(Boolean);
  return (
    <li className="flex flex-col">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((v) => !v)}
        className="relative hit-area inline-flex min-h-8 items-center gap-2 self-start rounded-md py-1 pr-2 text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
        data-testid="steps-fold"
      >
        <span aria-hidden className="flex w-[18px] justify-center">
          <span className={cn("size-[7px] rounded-full", segment.failed > 0 ? "bg-destructive" : "bg-grass")} />
        </span>
        <span>{words.join(" · ")}</span>
        {open ? <ChevronDown className="size-3.5" aria-hidden /> : <ChevronRight className="size-3.5" aria-hidden />}
      </button>
      {open && (
        <ol id={id} className="mt-1 flex flex-col">
          {children}
        </ol>
      )}
    </li>
  );
}

/** The timeline for an already-built list (also a part's steps). `extra` (the Orchestrator's
 *  parts) goes at the end of the last stretch; `extraCount` is how many steps it adds. */
export function StepTimeline({
  items,
  running,
  queued,
  since,
  extra,
  extraCount = 0,
  unfolded = false,
}: {
  items: StepItem[];
  running: boolean;
  queued?: boolean;
  since?: string;
  extra?: ReactNode;
  extraCount?: number;
  /** Never fold (a part's steps, opened from its line). */
  unfolded?: boolean;
}) {
  const t = useTranslations("tasks.agentSteps");
  const now = useNow(1000, running);
  const line = useLine(now);
  const segments = segmentItems(items);
  const busyTool = items.some((i) => i.kind === "tool" && RUNNING.has(i.call.status));
  const waiting = items.some((i) => i.kind === "tool" && (i.call.status === "awaiting_approval" || i.call.status === "awaiting_agent"));
  const lastSteps = segments.findLastIndex((s) => s.kind === "steps");

  return (
    <ol aria-label={t("title")} className="flex flex-col" data-testid="agent-steps">
      {segments.map((segment, i) => {
        if (segment.kind === "owner") return line(segment.item);
        const withExtra = i === lastSteps;
        const body = (
          <>
            {segment.items.map(line)}
            {withExtra && extra}
          </>
        );
        const steps = segment.steps + (withExtra ? extraCount : 0);
        // Running work (or work waiting for the owner) stays open and live; finished work folds.
        if (unfolded || running || waiting || steps < 2) return <Fragment key={segment.id}>{body}</Fragment>;
        return (
          <SegmentFold key={segment.id} segment={{ ...segment, steps }}>
            {body}
          </SegmentFold>
        );
      })}
      {lastSteps < 0 && extra}
      {running && !busyTool && !waiting && (
        <StatusLine tone="live" testId="step-live">
          <Thinking phases={queued ? [t("queued")] : [t("thinking"), t("pondering"), t("stillThinking")]} every={8} since={since} className="text-xs text-sky" />
        </StatusLine>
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

/** A task's process in the conversation: its steps, then `extra` (its parts). */
export function AgentSteps({
  taskId,
  status,
  events,
  result,
  extra,
  extraCount,
  unfolded,
}: {
  taskId: string;
  status: string;
  /** The task's events when the caller has them already (otherwise fetched here). */
  events?: EventOut[];
  /** The final answer is shown below on its own: not repeated as a step. */
  result?: string | null;
  extra?: ReactNode;
  extraCount?: number;
  unfolded?: boolean;
}) {
  const { items, since } = useStepItems(taskId, status, events, result);
  const running = status === "running" || status === "queued";
  if (items.length === 0 && !running && !extra) return null;
  return <StepTimeline items={items} running={running} queued={status === "queued"} since={since} extra={extra} extraCount={extraCount} unfolded={unfolded} />;
}
