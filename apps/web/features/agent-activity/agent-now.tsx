"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useMemo } from "react";

import { AgentMark } from "@/features/agents/agent-avatar";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

import { agentNow, type ActivityAgent, type AgentNow, type AgentState } from "./model";
import { cleanActivity } from "./text";

const PILL: Record<AgentState, string> = {
  free: "bg-muted text-muted-foreground",
  working: "bg-grass/15 text-grass",
  needsYou: "bg-amber-400/20 text-amber-800 dark:text-amber-200",
  failed: "bg-destructive/12 text-destructive",
};
const PILL_DOT: Record<AgentState, string> = {
  free: "bg-muted-foreground/50",
  working: "bg-grass",
  needsYou: "bg-amber-500",
  failed: "bg-destructive",
};

/** What one agent is doing now, from the realtime store (snapshot + live events). */
export function useAgentNow(agent: ActivityAgent): AgentNow {
  const tasks = useRealtimeStore((s) => s.tasks);
  const approvals = useRealtimeStore((s) => s.approvals);
  const runs = useRealtimeStore((s) => s.runs);
  const lastMessage = useRealtimeStore((s) => s.lastMessage);
  return useMemo(
    () => agentNow({ agents: { [agent.id]: agent }, tasks, approvals, runs, lastMessage }, agent),
    [agent, tasks, approvals, runs, lastMessage],
  );
}

/** «свободен» / «работает» / «ждёт вас» / «ошибка», the same pill on the agents page and in the chip. */
export function AgentStatePill({ now, className }: { now: AgentNow; className?: string }) {
  const t = useTranslations("agentActivity.agent");
  return (
    <span
      className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap", PILL[now.state], className)}
      data-testid="agent-state"
      data-state={now.state}
    >
      <span className={cn("size-1.5 rounded-full", PILL_DOT[now.state])} aria-hidden />
      {now.paused ? t("paused") : t(`state.${now.state}`)}
    </span>
  );
}

/** The task it holds (a link to it) and its latest step; when free, says so. */
export function AgentNowDetails({ now, onNavigate, className }: { now: AgentNow; onNavigate?: () => void; className?: string }) {
  const t = useTranslations("agentActivity");
  const title = now.task ? (cleanActivity(now.task.title, { words: 14, chars: 100 }) ?? t("untitled")) : null;
  return (
    <div className={cn("flex min-w-0 flex-col gap-0.5 text-sm", className)} data-testid="agent-now">
      {now.task ? (
        <Link href={taskHref(now.task.id)} onClick={onNavigate} className="flex min-w-0 items-baseline gap-1.5 hover:underline underline-offset-2">
          <span className="shrink-0 text-muted-foreground">{now.state === "failed" ? t("agent.stoppedOn") : t("agent.task")}</span>
          <span className="truncate font-medium">{title}</span>
        </Link>
      ) : (
        <span className="text-muted-foreground">{t(now.state === "failed" ? "agent.failedNoTask" : "agent.noTask")}</span>
      )}
      {now.lastStep && (
        <span className="truncate text-xs text-muted-foreground">
          {now.step > 0 ? t("agent.lastStepN", { step: now.step, what: now.lastStep }) : t("agent.lastStep", { what: now.lastStep })}
        </span>
      )}
    </div>
  );
}

/** One agent in the chip's panel: its mark, name and state, then what it does. */
export function AgentNowRow({ now, onNavigate }: { now: AgentNow; onNavigate?: () => void }) {
  const { agent } = now;
  return (
    <li className="flex min-w-0 items-start gap-2.5 rounded-xl px-2 py-2" data-testid="activity-agent" data-agent-id={agent.id}>
      <AgentMark name={agent.name} orchestrator={agent.agent_type === "orchestrator"} size={28} className="mt-0.5" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex min-w-0 items-center justify-between gap-2">
          <Link href="/agents" onClick={onNavigate} className="truncate text-sm font-medium hover:underline underline-offset-2">
            {agent.name}
          </Link>
          <AgentStatePill now={now} />
        </div>
        <AgentNowDetails now={now} onNavigate={onNavigate} />
      </div>
    </li>
  );
}
