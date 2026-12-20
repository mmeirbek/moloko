"use client";

import type { AgentOut, ModelOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { Send } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { AgentTaskControl } from "@/features/tasks/task-control";
import { agentKeys, listAgents, runAgent, setAgentModel, taskKeys } from "@/lib/api/agents";
import { listPickerModels, modelKeys } from "@/lib/api/chat";
import { useRealtimeStore } from "@/lib/realtime/store";

import { AgentMark } from "./agent-avatar";
import { AgentControls, isAgentBusy } from "./agent-controls";
import { StandingApprovals } from "./standing-approvals";
import { StatusBadge } from "./status-badge";

function ModelPicker({ agent, models }: { agent: AgentOut; models: ModelOut[] }) {
  const t = useTranslations("agents");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (id: string) => setAgentModel(agent.id, { model_config_id: id }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: agentKeys.all }),
  });
  // null = the first enabled one (the backend's order: the owner's default first).
  const current = models.some((m) => m.id === agent.model_config_id) ? agent.model_config_id! : models[0]!.id;
  return (
    <div className="flex flex-col gap-1">
      <label className="flex items-center gap-2 text-sm">
        <span className="text-muted-foreground">{t("model")}</span>
        <select
          value={current}
          disabled={save.isPending}
          onChange={(e) => save.mutate(e.target.value)}
          className="h-9 min-w-0 flex-1 bg-background px-2 text-sm card-frame"
        >
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.display_name || m.model}
            </option>
          ))}
        </select>
      </label>
      {save.error && <p role="alert" className="text-sm text-destructive">{toMessage(save.error).message}</p>}
    </div>
  );
}

/** The agent's tasks live on the one tasks page, filtered to this agent. */
function TasksLink({ agentId, name }: { agentId: string; name: string }) {
  const t = useTranslations("agents");
  return (
    <Link href={`/tasks?agent=${agentId}`} className="self-start text-sm font-medium text-sky underline-offset-2 hover:underline" data-testid="agent-tasks-link">
      {t("allTasks", { name })} →
    </Link>
  );
}

function AgentCard({ agent, models }: { agent: AgentOut; models: ModelOut[] | undefined }) {
  const t = useTranslations("agents");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const live = useRealtimeStore((s) => s.agents[agent.id]) ?? agent;
  const task = useRealtimeStore((s) => (live.current_task_id ? s.tasks[live.current_task_id] : undefined));
  const [taskTitle, setTaskTitle] = useState("");
  const run = useMutation({
    mutationFn: () => runAgent(agent.id, { title: taskTitle.trim(), description: "" }),
    onSuccess: () => {
      setTaskTitle("");
      void queryClient.invalidateQueries({ queryKey: agentKeys.all });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
    },
  });
  const own = models?.filter((m) => m.provider_kind === agent.runtime) ?? [];
  const connected = own.length > 0;

  return (
    // max-w-full: a long task title (a URL, a script) is cut, it never widens the page.
    <li className="flex max-w-full min-w-0 flex-col gap-3 rounded-2xl bg-surface p-4 card-frame" data-agent-id={agent.id}>
      <div className="flex items-start justify-between gap-2">
        <AgentMark name={live.name} size={36} />
        <div className="min-w-0 flex-1">
          <h2 className="truncate font-medium">{live.name}</h2>
          {models && !connected && (
            <p className="text-xs text-muted-foreground">
              {t.rich("notConnected", {
                link: (chunks) => (
                  <Link href="/settings/ai" className="underline underline-offset-2">
                    {chunks}
                  </Link>
                ),
              })}
            </p>
          )}
        </div>
        <StatusBadge status={live.status} />
      </div>
      {task && (
        <Link href={`/tasks/${task.id}`} className="truncate text-sm underline-offset-2 hover:underline">
          {t("currentTask")}: {task.title}
        </Link>
      )}
      {connected && <ModelPicker agent={live} models={own} />}
      <AgentControls agent={live} />
      <AgentTaskControl agentId={agent.id} currentTaskId={live.current_task_id} />
      {/* Not connected: the server says so on start (cli_not_connected) — or runs it on the offline mock. */}
      {!isAgentBusy(live) && (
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
      <TasksLink agentId={agent.id} name={live.name} />
      <StandingApprovals agentId={agent.id} permissions={live.permissions} />
    </li>
  );
}

/** The two agents, Claude Code and Codex: what each does now, its model and its controls. */
export function AgentsPanel() {
  const t = useTranslations("agents");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const agents = useQuery({ queryKey: agentKeys.all, queryFn: ({ signal }) => listAgents(signal) });
  const models = useQuery({ queryKey: modelKeys.picker, queryFn: ({ signal }) => listPickerModels(signal) });
  const shown = (agents.data ?? []).filter((a) => !a.archived_at);
  return (
    <div className="flex flex-col gap-4">
      <ul className="grid gap-3 md:grid-cols-2">
        {shown.map((a) => (
          <AgentCard key={a.id} agent={a} models={models.data} />
        ))}
      </ul>
      {agents.isPending && (
        <div role="status">
          <span className="sr-only">{tc("loading")}</span>
          <SkeletonRows rows={2} />
        </div>
      )}
      {agents.isError && !agents.data && (
        <div role="alert" className="flex flex-col items-start gap-2 rounded-xl border p-4 text-sm">
          <p>{toMessage(agents.error).message}</p>
          <Button variant="outline" size="sm" onClick={() => agents.refetch()}>
            {tc("retry")}
          </Button>
        </div>
      )}
      {agents.data && shown.length === 0 && <EmptyState title={t("empty")} className="rounded-2xl border border-dashed" />}
    </div>
  );
}
