"use client";

import type { AgentOut, EventOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { ExternalLink, Send, Settings2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { AgentControls } from "@/features/agents/agent-controls";
import { hasFullAccess } from "@/features/agents/agent-form-model";
import { FullAccessBadge } from "@/features/agents/agent-full-access";
import { StatusBadge } from "@/features/agents/status-badge";
import { ApprovalCard } from "@/features/approvals/approval-card";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { modelLabel } from "@/features/chat/model-picker";
import { MicButton } from "@/features/voice/mic-button";
import { agentKeys, runAgent, taskKeys } from "@/lib/api/agents";
import { listPickerModels, modelKeys } from "@/lib/api/chat";
import { api } from "@/lib/api/client";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";
import { TeamLine } from "@/features/agents/team-links";
import { AgentTaskControl } from "@/features/tasks/task-control";

import { cleanActivity } from "./hud";
import type { OfficeState } from "./model/state";
import { PixelPortrait } from "./pixel-portrait";

const recentEvents = (agentId: string, signal?: AbortSignal) =>
  api.request<EventOut[]>(`/events?agent_id=${agentId}&latest=true&limit=8`, {
    signal,
  });

/** Everything about one agent, with its controls: what it waits for from the owner comes first. */
export function AgentInspector({
  agent,
  state,
  onClose,
  className,
}: {
  agent: AgentOut;
  /** what the office shows it doing */
  state: OfficeState;
  onClose: () => void;
  className?: string;
}) {
  const tState = useTranslations("office.state");
  const t = useTranslations("office.inspector");
  const tf = useTranslations("agents.fullAccess");
  const tStatus = useTranslations("status");
  const tTypes = useTranslations("agents.types");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [showLogs, setShowLogs] = useState(false);
  // Escape closes the inspector (unless a dialog is open: it handles Escape itself).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const task = useRealtimeStore((s) => (agent.current_task_id ? s.tasks[agent.current_task_id] : undefined));
  const lastMessage = useRealtimeStore((s) => (task?.run_id ? s.lastMessage[task.run_id] : undefined));
  const now = cleanActivity(lastMessage?.text, { words: 12, chars: 90 });
  const allApprovals = useRealtimeStore((s) => s.approvals);
  const approvals = Object.values(allApprovals).filter((a) => a.agent_id === agent.id && a.status === "pending");
  const models = useQuery({
    queryKey: modelKeys.picker,
    queryFn: ({ signal }) => listPickerModels(signal),
  });
  const events = useQuery({
    queryKey: [...agentKeys.detail(agent.id), "events", agent.status],
    queryFn: ({ signal }) => recentEvents(agent.id, signal),
  });
  const [taskText, setTaskText] = useState("");
  const give = useMutation({
    mutationFn: () =>
      runAgent(agent.id, { title: taskText.split("\n")[0]!.slice(0, 200).trim() || agent.name, description: taskText }),
    onSuccess: () => {
      setTaskText("");
      void queryClient.invalidateQueries({ queryKey: agentKeys.all });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
    },
  });
  const model = models.data?.find((m) => m.id === agent.model_config_id);
  const isSub = agent.agent_type === "subagent";
  // Persistent agents sit and wait until the owner gives them work.
  const canTakeTask =
    agent.agent_type === "autonomous" && !agent.current_task_id && ["idle", "completed", "failed"].includes(agent.status);

  return (
    <aside
      aria-label={t("label", { name: agent.name })}
      className={cn(
        "flex min-h-0 flex-col gap-3 overflow-y-auto overscroll-contain bg-card p-4 text-sm",
        className,
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <PixelPortrait agentId={agent.id} size={40} />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-base font-semibold">{agent.name}</h2>
          <p className="text-xs text-muted-foreground">
            {tTypes(agent.agent_type as "autonomous")}
            {agent.specialization && ` · ${agent.specialization}`}
          </p>
          <p
            className={cn(
              "mt-0.5 text-xs font-medium",
              state === "needsOwner" ? "text-amber-700 dark:text-amber-300" : "text-foreground/80",
            )}
            data-testid="inspector-state"
          >
            {tState(state)}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <StatusBadge status={agent.status} />
          {hasFullAccess(agent) && <FullAccessBadge />}
          <Button size="icon" variant="ghost" className="-m-1 size-9" onClick={onClose} aria-label={t("close")}>
            <X />
          </Button>
        </div>
      </div>

      {approvals.map((a) => (
        <ApprovalCard key={a.id} approval={a} compact />
      ))}
      {task && (
        // Its task first, with what it is doing right now, and one tap to the task.
        <div className="flex flex-col gap-1.5 border border-sky/40 bg-sky/10 p-2.5" data-testid="inspector-task">
          <p className="text-xs text-muted-foreground">{t("task")}</p>
          <p className="font-medium break-words">{task.title}</p>
          {now && <p className="text-xs text-muted-foreground">{t("doingNow", { what: now })}</p>}
          <Button size="sm" asChild className="self-start">
            <Link href={`/tasks/${task.id}`}>
              <ExternalLink /> {t("openTask")}
            </Link>
          </Button>
        </div>
      )}
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-muted-foreground">{t("model")}</dt>
        <dd className="truncate">{model ? `${model.provider_name} · ${modelLabel(model)}` : t("defaultModel")}</dd>
        <dt className="text-muted-foreground">{t("autonomy")}</dt>
        <dd>{t(`autonomyLevels.${agent.autonomy_level as "supervised"}`)}</dd>
        <dt className="text-muted-foreground">{t("tools")}</dt>
        <dd className="truncate">
          {hasFullAccess(agent) ? tf("allTools") : agent.allowed_tools.length ? agent.allowed_tools.join(", ") : t("noTools")}
        </dd>
      </dl>

      {task && <TeamLine task={task} className="text-xs" />}
      {task?.result && <p className="line-clamp-4 bg-muted p-2 text-xs">{task.result}</p>}
      <AgentTaskControl agentId={agent.id} currentTaskId={agent.current_task_id ?? null} />

      {canTakeTask && (
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (taskText.trim()) give.mutate();
          }}
          data-testid="give-task"
        >
          <label htmlFor={`give-${agent.id}`} className="text-xs text-muted-foreground">
            {t("giveTaskHint")}
          </label>
          <textarea
            id={`give-${agent.id}`}
            rows={2}
            value={taskText}
            onChange={(e) => setTaskText(e.target.value)}
            placeholder={t("giveTaskPlaceholder")}
            className="bg-background px-2 py-1.5 text-base md:text-sm pixel-frame pixel-sunken"
          />
          {give.error && (
            <p role="alert" className="text-xs text-destructive">
              {toMessage(give.error).message}
            </p>
          )}
          <div className="flex items-center gap-1">
            <Button type="submit" size="sm" disabled={!taskText.trim() || give.isPending}>
              <Send /> {t("giveTask")}
            </Button>
            <MicButton onText={(spoken) => setTaskText((cur) => (cur ? `${cur.trimEnd()} ${spoken}` : spoken))} />
          </div>
        </form>
      )}

      <AgentControls agent={agent}>
        {task && (
          <Button size="sm" variant="ghost" asChild>
            <Link href={`/tasks/${task.id}`}>
              <ExternalLink /> {t("viewTask")}
            </Link>
          </Button>
        )}
        <Button size="sm" variant="ghost" onClick={() => setShowLogs((v) => !v)}>
          {t("logs")}
        </Button>
        {!isSub && (
          <Button size="sm" variant="ghost" asChild>
            <Link href={`/office/agents/${agent.id}`}>
              <Settings2 /> {t("settings")}
            </Link>
          </Button>
        )}
      </AgentControls>

      {showLogs && (
        <ol className="flex flex-col gap-0.5 border-t pt-2 text-xs">
          {events.data?.map((e) => (
            <li key={e.id} className="flex gap-2">
              <span className="text-muted-foreground tabular-nums">
                {format.dateTime(new Date(e.timestamp), {
                  timeStyle: "medium",
                })}
              </span>
              <span className="truncate">
                {e.type === "agent.status_changed"
                  ? tStatus(String((e.payload as { new_status?: string }).new_status) as "idle")
                  : e.type}
              </span>
            </li>
          ))}
        </ol>
      )}
    </aside>
  );
}
