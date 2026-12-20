"use client";

import type { TaskOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";

import { Ban, Network } from "@/components/icons";
import { useConfirm } from "@/components/ui/confirm";
import { Thinking } from "@/components/ui/thinking";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { taskBadge } from "@/features/agents/status-badge";
import { ACTIVE_TASK } from "@/features/tasks/task-control";
import { cancelTask, taskKeys } from "@/lib/api/agents";
import { getRunTree, runKeys } from "@/lib/api/runs";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";

/**
 * Under an owner's message the chat handed to the agents (by itself, or «Передать агентам»):
 * «Передаю Claude Code: <title>» linking to the task, how it goes, and its cancel while it runs —
 * the hand-off starts paid work, so the owner sees it and can stop it right here.
 */
export function HandoffLine({ runId, since }: { runId: string; since?: string }) {
  const queryClient = useQueryClient();
  // The same query as the timeline under it (RunProcess): one request.
  const tree = useQuery({ queryKey: runKeys.tree(runId), queryFn: ({ signal }) => getRunTree(runId, signal) });
  const live = useRealtimeStore((s) => (tree.data ? s.tasks[tree.data.task.id] : undefined));
  const task = live ?? tree.data?.task;
  if (!task) return null;
  return (
    <HandoffTaskLine
      task={task}
      since={since}
      onCancelled={() => void queryClient.invalidateQueries({ queryKey: runKeys.tree(runId) })}
    />
  );
}

/**
 * A hand-off that waited for its busy agent: the message gets the run only when the task starts,
 * and the chat has no event for that. Its task names the message and is in the live store.
 */
export function WaitingHandoffLine({ messageId, since }: { messageId: string; since?: string }) {
  const task = useRealtimeStore((s) =>
    Object.values(s.tasks).find((t) => t.extra?.chat_message_id === messageId),
  );
  if (!task) return null;
  return task.run_id ? <HandoffLine runId={task.run_id} since={since} /> : <HandoffTaskLine task={task} since={since} />;
}

function HandoffTaskLine({ task, since, onCancelled }: { task: TaskOut; since?: string; onCancelled?: () => void }) {
  const t = useTranslations("chat");
  const tStatus = useTranslations("status");
  const toMessage = useErrorMessage();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const agent = useRealtimeStore((s) => (task.agent_id ? s.agents[task.agent_id] : undefined));
  const cancel = useMutation({
    mutationFn: (id: string) => cancelTask(id),
    onSuccess: () => {
      onCancelled?.();
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
    },
  });
  const active = ACTIVE_TASK.has(task.status);
  const badge = taskBadge(task);
  const status = tStatus.has(badge as "completed") ? tStatus(badge as "completed") : badge;
  const inLine = badge === "in_line";
  return (
    <div className="flex max-w-full flex-col items-end gap-1 text-xs text-muted-foreground" data-testid="handoff-line">
      <p className="flex max-w-full flex-wrap items-center justify-end gap-x-2 gap-y-1">
        <Link href={taskHref(task)} className="inline-flex min-w-0 items-center gap-1 hover:underline">
          <Network className="size-3.5 shrink-0" aria-hidden />
          <span className="truncate">
            {agent ? t("handingOffTo", { agent: agent.name, title: task.title }) : t("handingOff", { title: task.title })}
          </span>
        </Link>
        {inLine ? (
          <span data-testid="handoff-status">{status}</span>
        ) : active ? (
          <Thinking label={t("agentsWorking")} since={since} className="text-xs" testId="agents-working" />
        ) : (
          <span data-testid="handoff-status">{status}</span>
        )}
        {active && (
          <button
            type="button"
            className="relative hit-area inline-flex items-center gap-1 underline-offset-2 hover:text-foreground hover:underline disabled:opacity-50"
            disabled={cancel.isPending}
            onClick={async () => {
              if (
                await confirm({
                  title: t("cancelHandoffConfirm", { title: task.title }),
                  confirmLabel: t("cancelHandoff"),
                  destructive: true,
                })
              )
                cancel.mutate(task.id);
            }}
            data-testid="handoff-cancel"
          >
            <Ban className="size-3.5" aria-hidden /> {t("cancelHandoff")}
          </button>
        )}
      </p>
      {cancel.error && (
        <p role="alert" className="text-destructive">
          {toMessage(cancel.error).message}
        </p>
      )}
    </div>
  );
}
