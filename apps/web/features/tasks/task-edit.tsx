"use client";

import type { TaskOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { agentKeys, listAgents, taskKeys, updateTask } from "@/lib/api/agents";

/** While the agent is not working on it the owner may still change what the task asks. */
export const EDITABLE_TASK = new Set(["created", "queued", "waiting", "waiting_approval"]);

/** «Изменить»: the task's title and description, and its agent before it starts (PATCH /tasks/{id}). */
export function TaskEditForm({ task, onDone }: { task: TaskOut; onDone: () => void }) {
  const t = useTranslations("tasks");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const notStarted = task.status === "created";
  const agents = useQuery({ queryKey: agentKeys.all, queryFn: ({ signal }) => listAgents(signal), enabled: notStarted });
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description ?? "");
  const [agentId, setAgentId] = useState(task.agent_id ?? "");
  const save = useMutation({
    mutationFn: () =>
      updateTask(task.id, {
        ...(title.trim() !== task.title ? { title: title.trim() } : {}),
        ...(description !== (task.description ?? "") ? { description } : {}),
        ...(notStarted && agentId !== (task.agent_id ?? "") ? { agent_id: agentId || null } : {}),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      onDone();
    },
  });
  const runnable = (agents.data ?? []).filter((a) => a.agent_type !== "subagent");

  function submit(e: FormEvent) {
    e.preventDefault();
    if (title.trim()) save.mutate();
  }

  return (
    <form onSubmit={submit} className="flex w-full min-w-0 flex-col gap-3 rounded-2xl bg-surface p-4 pixel-frame" data-testid="task-edit">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="task-edit-title">{t("title")}</Label>
        <Input id="task-edit-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} autoFocus />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="task-edit-description">{t("description")}</Label>
        <textarea
          id="task-edit-description"
          rows={5}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          className="w-full min-w-0 bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken"
        />
      </div>
      {notStarted ? (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="task-edit-agent">{t("agent")}</Label>
          <select
            id="task-edit-agent"
            value={agentId}
            onChange={(e) => setAgentId(e.target.value)}
            className="h-10 w-full min-w-0 bg-background px-2 text-sm pixel-frame pixel-sunken"
          >
            <option value="">{t("noAgent")}</option>
            {runnable.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">{t("edit.agentLocked")}</p>
      )}
      {save.error && <p role="alert" className="text-sm text-destructive">{toMessage(save.error).message}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={!title.trim() || save.isPending}>
          {t("edit.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancelForm")}
        </Button>
      </div>
    </form>
  );
}
