"use client";

import type { AgentOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { Plus, Send, Settings2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { SkeletonRows } from "@/components/ui/skeleton";
import { Input } from "@/components/ui/input";
import { PixelPortrait } from "@/features/office/pixel-portrait";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { agentKeys, listAgents, runAgent, taskKeys } from "@/lib/api/agents";
import { useRealtimeStore } from "@/lib/realtime/store";

import { AgentControls, isAgentBusy } from "./agent-controls";
import { hasFullAccess } from "./agent-form-model";
import { FullAccessBadge } from "./agent-full-access";
import { StatusBadge } from "./status-badge";
import { EmptyState } from "@/features/mascot/empty-state";

function AgentCard({ agent }: { agent: AgentOut }) {
  const t = useTranslations("agents");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const live = useRealtimeStore((s) => s.agents[agent.id]) ?? agent;
  const task = useRealtimeStore((s) => (live.current_task_id ? s.tasks[live.current_task_id] : undefined));
  const [taskTitle, setTaskTitle] = useState("");
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: agentKeys.all });
    void queryClient.invalidateQueries({ queryKey: taskKeys.all });
  };
  const run = useMutation({
    mutationFn: () => runAgent(agent.id, { title: taskTitle.trim(), description: "" }),
    onSuccess: () => {
      setTaskTitle("");
      invalidate();
    },
  });
  const busy = isAgentBusy(live);

  return (
    // max-w-full: a long task title (a URL, a script) is cut, it never widens the page.
    <li className="flex max-w-full min-w-0 flex-col gap-3 bg-card p-4 pixel-frame" data-agent-id={agent.id}>
      <div className="flex items-start justify-between gap-2">
        <PixelPortrait agentId={agent.id} size={36} />
        <div className="min-w-0 flex-1">
          <Link href={`/office/agents/${agent.id}`} className="block truncate font-medium hover:underline">
            {live.name}
          </Link>
          <p className="text-xs text-muted-foreground">
            {t(`types.${live.agent_type as "autonomous"}`)}
            {live.specialization ? ` · ${live.specialization}` : ""}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={live.status} />
          {hasFullAccess(live) && <FullAccessBadge />}
        </div>
      </div>
      {task && (
        <Link href={`/tasks/${task.id}`} className="truncate text-sm underline-offset-2 hover:underline">
          {t("currentTask")}: {task.title}
        </Link>
      )}
      <AgentControls agent={live}>
        <Button size="sm" variant="ghost" asChild className="ml-auto">
          <Link href={`/office/agents/${agent.id}`}>
            <Settings2 /> {t("configure")}
          </Link>
        </Button>
      </AgentControls>
      {!busy && (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (taskTitle.trim()) run.mutate();
          }}
        >
          <Input
            aria-label={t("giveTask")}
            placeholder={t("giveTask")}
            value={taskTitle}
            onChange={(e) => setTaskTitle(e.target.value)}
          />
          <Button size="icon" type="submit" aria-label={t("start")} disabled={!taskTitle.trim() || run.isPending}>
            <Send />
          </Button>
        </form>
      )}
      {run.error && <p role="alert" className="text-sm text-destructive">{toMessage(run.error).message}</p>}
    </li>
  );
}

export function AgentsPanel({ types }: { types?: string[] }) {
  const t = useTranslations("agents");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const agents = useQuery({ queryKey: agentKeys.all, queryFn: ({ signal }) => listAgents(signal) });
  const shown = (agents.data ?? []).filter((a) => !types || types.includes(a.agent_type));
  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <Button asChild>
          <Link href="/office/agents/new">
            <Plus /> {t("new")}
          </Link>
        </Button>
      </div>
      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {shown.map((a) => (
          <AgentCard key={a.id} agent={a} />
        ))}
      </ul>
      {agents.isPending && (
        <div role="status">
          <span className="sr-only">{tc("loading")}</span>
          <SkeletonRows rows={3} />
        </div>
      )}
      {agents.isError && !agents.data && (
        <div role="alert" className="flex flex-col items-start gap-2 border p-4 text-sm">
          <p>{toMessage(agents.error).message}</p>
          <Button variant="outline" size="sm" onClick={() => agents.refetch()}>
            {tc("retry")}
          </Button>
        </div>
      )}
      {agents.data && shown.length === 0 && (
        <EmptyState title={t("empty")} className="border border-dashed" />
      )}
    </div>
  );
}
