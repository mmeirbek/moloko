"use client";

import type { TaskOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Check, Copy, Paperclip, Pencil } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { AgentAvatar } from "@/features/agents/agent-avatar";
import { MadeHere } from "@/features/artifacts/artifact-card";
import { ChatActions } from "@/features/chat/chat-actions";
import { ChatFrame } from "@/features/chat/chat-frame";
import { MarkdownBody } from "@/features/chat/markdown";
import { ReadAloudButton } from "@/features/chat/read-aloud-button";
import { MilkBottle } from "@/features/mascot/milk-bottle";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { getTask, taskEvents, taskKeys } from "@/lib/api/agents";
import { useDocumentTitle } from "@/lib/hooks";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";

import { AgentSteps } from "./agent-steps";
import { ExportMenu } from "./export-menu";
import { ACTIVE_TASK } from "./task-control";
import { TaskComposer } from "./task-composer";
import { EDITABLE_TASK, TaskEditForm } from "./task-edit";
import { useTaskError } from "./task-error";
import { TaskOutcome } from "./task-outcome";
import { TaskProcess } from "./task-process";
import { TaskPictures } from "./task-pictures";
import { TaskPanel } from "./task-sidebar";
import { usePendingApprovals } from "./tool-calls";

/** Keeps a scrolled container at the bottom while new content arrives — unless the owner
 *  scrolled up to read (then it stays where they are). */
function useStickToBottom<T extends HTMLElement>(ready: boolean) {
  const ref = useRef<T>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let stuck = true;
    const onScroll = () => {
      stuck = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    };
    const observer = new MutationObserver(() => {
      if (stuck) el.scrollTop = el.scrollHeight;
    });
    observer.observe(el, { childList: true, subtree: true, characterData: true });
    el.addEventListener("scroll", onScroll, { passive: true });
    el.scrollTop = el.scrollHeight;
    return () => {
      observer.disconnect();
      el.removeEventListener("scroll", onScroll);
    };
  }, [ready]); // the conversation mounts once the task has loaded
  return ref;
}

/** The owner's message, on the right like in the chat (with the files it brought from the chat). */
function OwnerBubble({ text, at, testId, files }: { text: string; at?: string; testId?: string; files?: string[] }) {
  const t = useTranslations("tasks.composer");
  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="max-w-[85%] rounded-2xl bg-muted px-4 py-2.5 whitespace-pre-wrap break-words text-foreground" data-testid={testId}>
        {text}
        {files && files.length > 0 && (
          <p className="mt-1.5 flex items-start gap-1 text-xs text-muted-foreground">
            <Paperclip className="mt-0.5 size-3 shrink-0" aria-hidden />
            {t("filesNote", { paths: files.join(", ") })}
          </p>
        )}
      </div>
      {at && <span className="text-xs text-muted-foreground">{at}</span>}
    </div>
  );
}

/** Files the task itself came with (from the chat): in its folder, named in its request. */
function taskFiles(task: TaskOut): string[] {
  const files = task.extra?.files;
  return Array.isArray(files) ? files.filter((f): f is string => typeof f === "string") : [];
}

/** The owner's reply this attempt was started with (the task's chat), if any. */
function latestReply(task: TaskOut): string | null {
  const turns = task.extra?.follow_ups;
  if (!Array.isArray(turns) || turns.length === 0) return null;
  const last = turns[turns.length - 1] as { reply?: unknown };
  return typeof last.reply === "string" && last.reply.trim() ? last.reply : null;
}

/** How far a task got: a bottle filling with milk and the percent (in the header). */
function Progress({ status, progress }: { status: string; progress: number }) {
  const done = status === "completed";
  const value = done ? 100 : Math.max(0, Math.min(99, Math.round(progress)));
  return (
    <span className="inline-flex items-center gap-1 text-xs text-muted-foreground tabular-nums" data-testid="turn-progress">
      <MilkBottle percent={value} done={done} size={16} />
      {value}%
    </span>
  );
}

/** An agent's answer in the chat: its face on the left (as moloko's logo on a chat answer), a
 *  quiet line with who it is, then its work and its words. */
function AgentAnswer({
  task,
  label,
  children,
  testId,
}: {
  task: TaskOut;
  label?: string;
  children: React.ReactNode;
  testId?: string;
}) {
  const name = useRealtimeStore((s) => (task.agent_id ? s.agents[task.agent_id]?.name : undefined));
  return (
    <div className="flex gap-3" data-testid={testId}>
      {/* the face feels how this turn went: busy, waiting for you, happy when done, sad when it broke;
          phones: in the name's line, so the work below gets the whole width */}
      <AgentAvatar agentId={task.agent_id} size={28} status={task.status} animated className="mt-0.5 max-sm:hidden" />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <p className="flex min-h-7 flex-wrap items-center gap-x-2 text-sm">
          <AgentAvatar agentId={task.agent_id} size={22} status={task.status} animated className="sm:hidden" />
          {task.agent_id ? (
            <Link href={`/office/agents/${task.agent_id}`} className="font-medium hover:underline">
              {name ?? "—"}
            </Link>
          ) : (
            <span className="font-medium">—</span>
          )}
          {label && <span className="text-muted-foreground">{label}</span>}
        </p>
        {children}
      </div>
    </div>
  );
}

/** The answer's words and, under them, what a chat answer has: copy, read aloud, export. */
function AnswerText({ task }: { task: TaskOut }) {
  const t = useTranslations("chat");
  const [copied, setCopied] = useState(false);
  const text = task.result ?? "";
  return (
    <>
      <div className="print-area max-w-full text-sm leading-relaxed" data-testid="task-result">
        <MarkdownBody text={text} />
      </div>
      <div className="-ml-2 flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
        <Button
          variant="ghost"
          size="icon"
          className="size-8 text-muted-foreground"
          aria-label={t("copy")}
          title={t("copy")}
          onClick={() => void navigator.clipboard?.writeText(text).then(() => setCopied(true))}
        >
          {copied ? <Check /> : <Copy />}
        </Button>
        <ReadAloudButton id={task.id} text={text} />
        <ExportMenu taskId={task.id} title={task.title} />
      </div>
    </>
  );
}

/** The attempts this one continues, oldest first: each the owner's message and the agent's
 *  answer (its steps folded into one line) — so a continued task reads as one chat. */
function EarlierTurns({ taskId, depth }: { taskId: string; depth: number }) {
  const t = useTranslations("tasks.chat");
  const taskError = useTaskError();
  const format = useFormatter();
  const [steps, setSteps] = useState(false);
  const detail = useQuery({ queryKey: taskKeys.detail(taskId), queryFn: ({ signal }) => getTask(taskId, signal) });
  const prev = detail.data?.task;
  if (!prev) return null;
  const before = typeof prev.extra?.continued_from === "string" ? prev.extra.continued_from : null;
  const reply = before ? latestReply(prev) : null;
  return (
    <>
      {before && depth < 10 && <EarlierTurns taskId={before} depth={depth + 1} />}
      {(!before || reply) && (
        <OwnerBubble
          text={reply ?? (prev.description?.trim() || prev.title)}
          files={reply ? undefined : taskFiles(prev)}
          at={format.dateTime(new Date(prev.created_at), { dateStyle: "short", timeStyle: "short" })}
        />
      )}
      <TaskPictures taskId={prev.id} status={prev.status}>
        <AgentAnswer task={prev} label={t("earlier")} testId="earlier-turn">
        <button
          type="button"
          className="relative hit-area self-start text-xs text-muted-foreground hover:text-foreground"
          aria-expanded={steps}
          onClick={() => setSteps((v) => !v)}
        >
          {steps ? t("hideSteps") : t("showSteps")}
        </button>
        {steps && <AgentSteps taskId={prev.id} status={prev.status} result={prev.result} />}
        {prev.result ? (
          <div className="text-sm leading-relaxed">
            <MarkdownBody text={prev.result} />
          </div>
        ) : prev.status === "failed" ? (
          <p className="text-sm text-destructive">{taskError(prev)}</p>
        ) : null}
        </AgentAnswer>
      </TaskPictures>
    </>
  );
}

/**
 * A task, opened: the same screen as a chat (#122). The owner's request on the right, the
 * agent's answer on the left with its work on the timeline (Claude Code style) and its words
 * below, the chat's own message box at the bottom; the task's state, model, approvals, changes
 * and cost are in the chat's right panel.
 */
export function TaskChat({ taskId }: { taskId: string }) {
  const t = useTranslations("tasks");
  const tChat = useTranslations("tasks.chat");
  const tc = useTranslations("common");
  const taskError = useTaskError();
  const format = useFormatter();
  const detail = useQuery({ queryKey: taskKeys.detail(taskId), queryFn: ({ signal }) => getTask(taskId, signal) });
  const events = useQuery({ queryKey: taskKeys.events(taskId), queryFn: ({ signal }) => taskEvents(taskId, signal) });
  const live = useRealtimeStore((s) => s.tasks[taskId]);
  const task = live ?? detail.data?.task;
  useDocumentTitle(task?.title);
  const mainIsOrchestrator = useRealtimeStore((s) => (task?.agent_id ? s.agents[task.agent_id]?.agent_type === "orchestrator" : false));
  const subtasks = detail.data?.subtasks ?? [];
  const waiting = usePendingApprovals([taskId, ...subtasks.map((s) => s.id)]);
  const scroller = useStickToBottom<HTMLDivElement>(Boolean(task));
  const [editing, setEditing] = useState(false);

  if (!task) return detail.isError ? <ErrorState error={detail.error} onRetry={() => detail.refetch()} /> : <LoadingState />;
  const run = detail.data?.run;
  const continuedFrom = typeof task.extra?.continued_from === "string" ? task.extra.continued_from : null;
  // What the owner wrote for this attempt: the task itself, or — continuing the chat — the reply.
  const reply = continuedFrom ? latestReply(task) : null;

  return (
    <ChatFrame
      kind="task"
      title={task.title}
      meta={<Progress status={task.status} progress={task.progress} />}
      // The star and the project from the task as listed (a live copy may be older).
      actions={<ChatActions item={{ kind: "task", id: task.id }} title={task.title} starredAt={detail.data?.task.starred_at} projectId={detail.data?.task.project_id} />}
      panel={<TaskPanel task={task} run={run} subtasks={subtasks} inTask />}
      badge={waiting.length > 0}
    >
      <div ref={scroller} role="log" aria-label={tChat("label")} className="flex min-h-0 flex-1 flex-col overflow-y-auto" data-testid="task-chat">
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-1 py-6">
          {/* Earlier in this chat (the attempts this one continues), then the owner's message */}
          {continuedFrom && <EarlierTurns taskId={continuedFrom} depth={0} />}
          {continuedFrom && !reply ? (
            <Link href={taskHref(continuedFrom)} className="self-center text-xs underline underline-offset-2">
              {t("control.continuedFrom")}
            </Link>
          ) : editing && !reply ? (
            <TaskEditForm task={task} onDone={() => setEditing(false)} />
          ) : (
            <div className="flex flex-col items-end gap-1">
              <OwnerBubble
                text={reply ?? (task.description?.trim() || task.title)}
                files={reply ? undefined : taskFiles(task)}
                at={format.dateTime(new Date(task.created_at), { dateStyle: "short", timeStyle: "short" })}
                testId="task-request"
              />
              {!reply && EDITABLE_TASK.has(task.status) && (
                <Button variant="ghost" size="sm" onClick={() => setEditing(true)} data-testid="task-edit-open">
                  <Pencil /> {t("edit.open")}
                </Button>
              )}
            </div>
          )}

          <TaskPictures taskId={task.id} status={task.status}>
          <AgentAnswer task={task} label={mainIsOrchestrator ? tChat("orchestratorLabel") : undefined} testId="task-main-turn">
            <TaskProcess task={task} subtasks={subtasks} events={events.data} />
            {task.result && <AnswerText task={task} />}
            <MadeHere filter={{ taskId: task.id }} />
            {!ACTIVE_TASK.has(task.status) && <TaskOutcome task={task} parts={subtasks} />}
            {task.status === "failed" && (
              <section role="alert" className="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
                {task.error_code === "agent_budget_exceeded" && task.agent_id ? (
                  // A readable reason in the owner's language, and where to raise the budget.
                  <p className="mb-1">
                    {t("agentBudgetExceeded")}{" "}
                    <Link href={`/office/agents/${task.agent_id}`} className="underline underline-offset-2">
                      {t("openAgent")}
                    </Link>
                  </p>
                ) : null}
                <p>{taskError(task)}</p>
                <p className="mt-1 font-mono text-xs text-muted-foreground">
                  {task.error_code} · {tc("errorId", { id: task.error_id ?? "—" })}
                </p>
              </section>
            )}
          </AgentAnswer>
          </TaskPictures>
        </div>
      </div>

      {/* The chat's message box: to the working agent, or continuing the task. */}
      <footer className="mx-auto w-full max-w-3xl pt-2" data-testid="task-composer">
        <TaskComposer task={task} chatId={run?.conversation_id} />
      </footer>
    </ChatFrame>
  );
}
