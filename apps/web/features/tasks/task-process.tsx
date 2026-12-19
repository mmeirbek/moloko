"use client";

import type { EventOut, TaskOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";

import { getRunTree, runKeys } from "@/lib/api/runs";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";

import { AgentSteps } from "./agent-steps";
import { StepBox, StepLine } from "./step-line";
import { PlanApproval } from "./plan-approval";
import { TaskChecklist } from "./task-checklist";
import { ACTIVE_TASK } from "./task-control";
import { TaskApprovals } from "./tool-calls";

/** A part of the Orchestrator's plan, as Claude Code's «Agent: …» line: who does it and what,
 *  the assignment (IN) and its answer (OUT) in the box; a tap on the line opens its own steps. */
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
      label={<span data-testid="part-agent">{name ?? "—"}</span>}
      colon
      title={live.title}
      suffix={active && live.progress > 0 ? `${status} · ${Math.round(live.progress)}%` : status}
      live={active}
      box={<StepBox input={live.description?.trim() || null} output={live.result} failed={failed} />}
      hidden={
        <div className="flex flex-col gap-1 border-l pl-3">
          <AgentSteps taskId={live.id} status={live.status} result={live.result} unfolded />
          <Link href={taskHref(live)} className="relative hit-area self-start text-xs text-muted-foreground underline-offset-2 hover:underline">
            {t("openPart")}
          </Link>
        </div>
      }
      testId="step-part"
    />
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
      <AgentSteps
        taskId={task.id}
        status={task.status}
        events={events}
        result={task.result}
        extra={subtasks.map((s) => (
          <PartLine key={s.id} part={s} />
        ))}
        extraCount={subtasks.length}
        // the plan's parts are working: live work stays open, it only folds once finished
        unfolded={task.status === "waiting" && task.status_reason === "waiting_for_subtasks"}
      />
      <TaskChecklist items={task.checklist} />
      <TaskApprovals taskIds={[task.id, ...subtasks.map((s) => s.id)]} />
      {task.status === "waiting" && task.status_reason === "plan_approval" && <PlanApproval taskId={task.id} />}
      {task.status === "waiting" && task.status_reason === "unknown_outcome" && (
        <section role="alert" className="rounded-xl border border-amber-400/50 bg-amber-400/10 p-4 text-sm">
          {t("unknownOutcome")}
        </section>
      )}
    </div>
  );
}

/**
 * Work handed to the agents from a chat («Отдать агентам»), under the owner's message: the same
 * timeline as in a task — live while they work, folded into «N шагов» once done.
 */
export function RunProcess({ runId }: { runId: string }) {
  const tree = useQuery({ queryKey: runKeys.tree(runId), queryFn: ({ signal }) => getRunTree(runId, signal) });
  const live = useRealtimeStore((s) => (tree.data ? s.tasks[tree.data.task.id] : undefined));
  const task = live ?? tree.data?.task;
  if (!task || !tree.data) return null;
  return (
    <div className="flex w-full flex-col self-stretch text-left" data-testid="run-process">
      <TaskProcess task={task} subtasks={tree.data.subtasks} />
    </div>
  );
}
