"use client";

import type { EventOut, TaskOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { ChevronDown, ChevronRight } from "@/components/icons";
import { MarkdownBody } from "@/features/chat/markdown";
import { getRunTree, runKeys } from "@/lib/api/runs";
import { useRealtimeStore } from "@/lib/realtime/store";

import { AgentSteps, StepLine } from "./agent-steps";
import { PlanApproval } from "./plan-approval";
import { ACTIVE_TASK } from "./task-control";
import { TaskApprovals } from "./tool-calls";

/** A part of the Orchestrator's plan, as one line on the timeline: who does it and what; a tap
 *  opens that agent's own steps and its result. */
function PartLine({ part }: { part: TaskOut }) {
  const t = useTranslations("tasks.chat");
  const tStatus = useTranslations("status");
  const live = useRealtimeStore((s) => s.tasks[part.id]) ?? part;
  const name = useRealtimeStore((s) => (live.agent_id ? s.agents[live.agent_id]?.name : undefined));
  const active = ACTIVE_TASK.has(live.status);
  const failed = live.status === "failed" || live.status === "cancelled";
  const status = tStatus.has(live.status as "completed") ? tStatus(live.status as "completed").toLowerCase() : live.status;
  return (
    <StepLine
      tone={active ? "live" : failed ? "failed" : "done"}
      name={<span data-testid="part-agent">{name ?? "—"}</span>}
      description={live.task_type === "consult" ? t("consult", { title: live.title }) : t("part", { title: live.title })}
      suffix={active && live.progress > 0 ? `${status} · ${Math.round(live.progress)}%` : status}
      live={active}
      testId="step-part"
    >
      <AgentSteps taskId={live.id} status={live.status} result={live.result} />
      {live.result && (
        <div className="text-sm leading-relaxed">
          <MarkdownBody text={live.result} />
        </div>
      )}
      <Link href={`/tasks/${live.id}`} className="relative hit-area self-start text-xs text-muted-foreground underline-offset-2 hover:underline">
        {t("openPart")}
      </Link>
    </StepLine>
  );
}

/**
 * How the agents work on a task, inline in a chat: the steps (and the Orchestrator's parts) on
 * the timeline, then whatever waits for the owner right where the agent asks — approvals, the
 * plan to approve, an outcome to check.
 */
export function TaskProcess({ task, subtasks, events }: { task: TaskOut; subtasks: TaskOut[]; events?: EventOut[] }) {
  const t = useTranslations("tasks");
  return (
    <div className="flex flex-col gap-3">
      <AgentSteps taskId={task.id} status={task.status} events={events} result={task.result}>
        {subtasks.map((s) => (
          <PartLine key={s.id} part={s} />
        ))}
      </AgentSteps>
      <TaskApprovals taskIds={[task.id, ...subtasks.map((s) => s.id)]} />
      {task.status === "waiting" && task.status_reason === "plan_approval" && <PlanApproval taskId={task.id} />}
      {task.status === "waiting" && task.status_reason === "unknown_outcome" && (
        <section role="alert" className="border border-amber-400/50 bg-amber-400/10 p-4 text-sm">
          {t("unknownOutcome")}
        </section>
      )}
    </div>
  );
}

/**
 * Work handed to the agents from a chat («Отдать агентам»), under the owner's message: the same
 * timeline as in a task. While they work it is open; once their answer is in the chat it folds
 * into one line.
 */
export function RunProcess({ runId, answered }: { runId: string; answered: boolean }) {
  const t = useTranslations("tasks.chat");
  const tree = useQuery({ queryKey: runKeys.tree(runId), queryFn: ({ signal }) => getRunTree(runId, signal) });
  const live = useRealtimeStore((s) => (tree.data ? s.tasks[tree.data.task.id] : undefined));
  const [open, setOpen] = useState<boolean | null>(null);
  const task = live ?? tree.data?.task;
  if (!task || !tree.data) return null;
  const shown = open ?? !answered;
  return (
    <div className="flex w-full flex-col gap-1 self-stretch text-left" data-testid="run-process">
      <button
        type="button"
        className="relative hit-area inline-flex items-center gap-1 self-start text-xs text-muted-foreground hover:text-foreground"
        aria-expanded={shown}
        onClick={() => setOpen(!shown)}
      >
        {shown ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        {shown ? t("hideSteps") : t("showSteps")}
      </button>
      {shown && <TaskProcess task={task} subtasks={tree.data.subtasks} />}
    </div>
  );
}
