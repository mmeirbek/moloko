"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useMemo } from "react";

import { AgentAvatar } from "@/features/agents/agent-avatar";
import { useNow } from "@/lib/hooks";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

import {
  agentsAside,
  minutesOf,
  summarize,
  unseenFailures,
  workTree,
  type ActivityAgent,
  type NodeState,
  type Tone,
  type WorkNode,
} from "./model";
import { cleanActivity } from "./text";

export const DOT: Record<Tone, string> = {
  waiting: "bg-amber-400",
  failed: "bg-destructive",
  running: "bg-grass",
  idle: "bg-muted-foreground/50",
};

const NODE_DOT: Record<NodeState, string> = {
  needsOwner: DOT.waiting,
  running: DOT.running,
  blocked: "bg-sky",
  paused: "bg-amber-400/60",
  queued: "bg-muted-foreground/50",
  done: "bg-grass/50",
  failed: DOT.failed,
  cancelled: "bg-muted-foreground/30",
};

/** The store as the model reads it, and the minute clock for "how long". */
export function useActivity(seenAt: number, everyMs = 60_000, active = true) {
  const agents = useRealtimeStore((s) => s.agents);
  const tasks = useRealtimeStore((s) => s.tasks);
  const approvals = useRealtimeStore((s) => s.approvals);
  const runs = useRealtimeStore((s) => s.runs);
  const lastMessage = useRealtimeStore((s) => s.lastMessage);
  const now = useNow(everyMs, active);
  return useMemo(() => {
    const src = { agents, tasks, approvals, runs, lastMessage };
    return { src, now, summary: summarize(src, seenAt, now) };
  }, [agents, tasks, approvals, runs, lastMessage, seenAt, now]);
}

function Duration({ ms }: { ms: number }) {
  const t = useTranslations("agentActivity");
  if (!Number.isFinite(ms)) return null;
  const { h, m } = minutesOf(ms);
  return <span className="tabular-nums">{h > 0 ? t("hours", { h, m }) : m > 0 ? t("minutes", { m }) : t("lessThanMinute")}</span>;
}

function Node({ node, now, onNavigate }: { node: WorkNode; now: number; onNavigate?: () => void }) {
  const t = useTranslations("agentActivity");
  const title = cleanActivity(node.task.title, { words: 12, chars: 90 }) ?? t("untitled");
  const done = node.children.filter((c) => c.state === "done").length;
  const progress =
    node.children.length > 0
      ? t("parts", { done, all: node.children.length })
      : node.percent !== null
        ? `${node.percent}%`
        : node.step > 0
          ? t("step", { step: node.step })
          : null;
  return (
    <li className="flex flex-col" data-testid="activity-node" data-state={node.state}>
      <Link
        href={taskHref(node.task.id)}
        onClick={onNavigate}
        className="flex min-w-0 items-start gap-2.5 rounded-lg px-2 py-1.5 hover:bg-accent"
      >
        {node.agent ? (
          <AgentAvatar agentId={node.agent.id} size={24} className="mt-0.5 shrink-0" />
        ) : (
          <span className="mt-0.5 size-6 shrink-0 rounded-full bg-muted" aria-hidden />
        )}
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="flex min-w-0 items-center gap-1.5 text-sm">
            <span className={cn("size-2 shrink-0 rounded-full", NODE_DOT[node.state])} aria-hidden />
            <span className="truncate font-medium">{title}</span>
          </span>
          <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 text-xs text-muted-foreground">
            <span>{node.agent?.name ?? t("noAgent")}</span>
            <span aria-hidden>·</span>
            <span className={cn(node.state === "needsOwner" && "font-medium text-amber-700 dark:text-amber-300", node.state === "failed" && "text-destructive")}>
              {t(`state.${node.state}`)}
            </span>
            {progress && (
              <>
                <span aria-hidden>·</span>
                <span>{progress}</span>
              </>
            )}
            {node.state !== "queued" && (
              <>
                <span aria-hidden>·</span>
                <Duration ms={(node.until ?? now) - node.since} />
              </>
            )}
          </span>
          {node.activity && <span className="truncate text-xs">{t("now", { what: node.activity })}</span>}
          {node.waitsFor.length > 0 && (
            <span className="truncate text-xs text-muted-foreground">{t("waitsFor", { what: node.waitsFor.join(", ") })}</span>
          )}
        </span>
      </Link>
      {node.children.length > 0 && (
        <ul className="ml-5 flex flex-col border-l pl-1.5">
          {node.children.map((child) => (
            <Node key={child.task.id} node={child} now={now} onNavigate={onNavigate} />
          ))}
        </ul>
      )}
    </li>
  );
}

function AgentLink({ agent, onPick, onNavigate }: { agent: ActivityAgent; onPick?: (a: ActivityAgent) => void; onNavigate?: () => void }) {
  const inner = (
    <>
      <AgentAvatar agentId={agent.id} size={20} />
      <span className="max-w-32 truncate">{agent.name}</span>
    </>
  );
  const cls = "flex h-8 items-center gap-1.5 rounded-full border bg-background pr-3 pl-1 text-xs hover:bg-accent";
  if (onPick) {
    return (
      <button type="button" className={cls} onClick={() => onPick(agent)} data-testid="activity-agent">
        {inner}
      </button>
    );
  }
  return (
    <Link href={`/agents/${agent.id}`} onClick={onNavigate} className={cls} data-testid="activity-agent">
      {inner}
    </Link>
  );
}

/**
 * What the agents are doing now, as a tree: each piece of work with its agent, state, what it
 * does this minute and for how long; the Orchestrator's parts under its task, with whom each
 * waits for. Then failures the owner has not seen, then the free agents. The chip's panel and
 * the island show it. `onPickAgent`: the island makes a tapped free agent the next task's addressee.
 */
export function WorkTree({
  seenAt,
  onNavigate,
  onPickAgent,
  className,
}: {
  seenAt: number;
  onNavigate?: () => void;
  onPickAgent?: (agent: ActivityAgent) => void;
  className?: string;
}) {
  const t = useTranslations("agentActivity");
  const { src, now, summary } = useActivity(seenAt, 30_000);
  const tree = useMemo(() => workTree(src), [src]);
  const aside = useMemo(() => agentsAside(src, tree), [src, tree]);
  const failures = useMemo(() => unseenFailures(src.tasks, seenAt, now), [src.tasks, seenAt, now]);

  return (
    <div className={cn("flex min-h-0 flex-col gap-4", className)} data-testid="activity-tree">
      {summary.waiting > 0 && (
        <Link
          href="/approvals"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-xl border border-amber-400/50 bg-amber-400/15 px-3 py-2 text-sm font-medium text-amber-900 hover:bg-amber-400/25 dark:text-amber-100"
          data-testid="activity-approvals"
        >
          <span className={cn("size-2 rounded-full", DOT.waiting)} aria-hidden />
          <span className="flex-1">{t("needsYou", { count: summary.waiting })}</span>
          <span className="text-xs underline underline-offset-2">{t("openApprovals")}</span>
        </Link>
      )}

      <section aria-labelledby="activity-now" className="flex flex-col gap-1">
        <h3 id="activity-now" className="px-2 text-xs font-medium text-muted-foreground">
          {t("nowTitle")}
        </h3>
        {tree.length === 0 && aside.busy.length === 0 ? (
          <p className="px-2 text-sm text-muted-foreground" data-testid="activity-quiet">
            {t("quiet")}
          </p>
        ) : (
          <ul className="flex flex-col">
            {tree.map((node) => (
              <Node key={node.task.id} node={node} now={now} onNavigate={onNavigate} />
            ))}
            {aside.busy.map((agent) => (
              <li key={agent.id} className="flex items-center gap-2 px-2 py-1.5 text-sm">
                <span className={cn("size-2 rounded-full", DOT.running)} aria-hidden />
                <span className="truncate">{agent.name}</span>
                <span className="text-xs text-muted-foreground">{t("state.running")}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {failures.length > 0 && (
        <section aria-labelledby="activity-failed" className="flex flex-col gap-1">
          <h3 id="activity-failed" className="px-2 text-xs font-medium text-destructive">
            {t("failedTitle")}
          </h3>
          <ul className="flex flex-col">
            {failures.slice(0, 5).map((task) => (
              <li key={task.id}>
                <Link
                  href={taskHref(task.id)}
                  onClick={onNavigate}
                  className="flex min-w-0 items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-accent"
                  data-testid="activity-failure"
                >
                  <span className={cn("size-2 shrink-0 rounded-full", DOT.failed)} aria-hidden />
                  <span className="truncate">{cleanActivity(task.title, { words: 12, chars: 90 }) ?? t("untitled")}</span>
                  <span className="ml-auto shrink-0 text-xs text-muted-foreground">
                    {task.agent_id ? src.agents[task.agent_id]?.name : null}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {aside.free.length > 0 && (
        <section aria-labelledby="activity-free" className="flex flex-col gap-1.5">
          <h3 id="activity-free" className="px-2 text-xs font-medium text-muted-foreground">
            {onPickAgent ? t("freePick") : t("free")}
          </h3>
          <div className="flex flex-wrap gap-1.5 px-2">
            {aside.free.map((agent) => (
              <AgentLink key={agent.id} agent={agent} onPick={onPickAgent} onNavigate={onNavigate} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
