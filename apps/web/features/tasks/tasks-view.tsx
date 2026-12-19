"use client";

import type { TaskOut } from "@moloko/shared-types";
import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useNow, useTranslations } from "next-intl";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Plus, Search } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SkeletonRows } from "@/components/ui/skeleton";
import { StatusBadge, taskBadge } from "@/features/agents/status-badge";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { agentKeys, createTask, listAgents, listTasks, taskKeys } from "@/lib/api/agents";
import { useDebounced } from "@/lib/hooks";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn, notAfter } from "@/lib/utils";
import { EmptyState } from "@/components/ui/empty-state";

const FILTERS = ["all", "active", "completed", "failed", "cancelled"] as const;

function NewTaskForm({ onDone }: { onDone: () => void }) {
  const t = useTranslations("tasks");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const agents = useQuery({ queryKey: agentKeys.all, queryFn: ({ signal }) => listAgents(signal) });
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  // Claude Code unless the owner picks Codex (or «без агента»: a draft).
  const [picked, setPicked] = useState<string | null>(null);
  const runnable = agents.data ?? [];
  const agentId = picked ?? runnable[0]?.id ?? "";
  const create = useMutation({
    mutationFn: () =>
      createTask({ title: title.trim(), description, agent_id: agentId || null, start: Boolean(agentId) }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      onDone();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    if (title.trim()) create.mutate();
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 rounded-2xl bg-surface p-4 card-frame">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="task-title">{t("title")}</Label>
        <Input id="task-title" value={title} onChange={(e) => setTitle(e.target.value)} autoFocus />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="task-description">{t("description")}</Label>
        <textarea
          id="task-description"
          rows={4}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          className="bg-background px-3 py-2 text-base md:text-sm card-frame"
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="task-agent">{t("agent")}</Label>
        <select
          id="task-agent"
          value={agentId}
          onChange={(e) => setPicked(e.target.value)}
          className="h-10 bg-background px-2 text-sm card-frame"
        >
          <option value="">{t("noAgent")}</option>
          {runnable.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </div>
      {create.error && <p role="alert" className="text-sm text-destructive">{toMessage(create.error).message}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={!title.trim() || create.isPending}>
          {agentId ? t("createAndStart") : t("create")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancelForm")}
        </Button>
      </div>
    </form>
  );
}

function TaskRow({ task, now }: { task: TaskOut; now: Date }) {
  const live = useRealtimeStore((s) => s.tasks[task.id]) ?? task;
  const agentName = useRealtimeStore((s) => (live.agent_id ? s.agents[live.agent_id]?.name : undefined));
  const format = useFormatter();
  return (
    <li>
      <Link
        href={`/tasks/${task.id}`}
        className="flex items-center justify-between gap-3 px-3 py-3 hover:bg-accent/60"
      >
        <div className="min-w-0">
          <p className="truncate font-medium">{live.title}</p>
          <p className="truncate text-xs text-muted-foreground">
            {agentName ?? "—"} · {format.relativeTime(notAfter(new Date(live.created_at), now), now)}
            {live.attempt > 1 && ` · #${live.attempt}`}
          </p>
        </div>
        <StatusBadge status={taskBadge(live)} />
      </Link>
    </li>
  );
}

/** /tasks: the one list of all tasks (the agents page links here, `?agent=<id>` for one agent's). */
export function TasksView({ agentId: initialAgent = "" }: { agentId?: string }) {
  const t = useTranslations("tasks");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const [q, setQ] = useState("");
  const query = useDebounced(q.trim());
  const [creating, setCreating] = useState(false);
  const [agentId, setAgentId] = useState(initialAgent);
  const agents = useQuery({ queryKey: agentKeys.all, queryFn: ({ signal }) => listAgents(signal) });
  const shown = (agents.data ?? []).filter((a) => !a.archived_at);
  const now = useNow({ updateInterval: 60_000 }); // "5 minutes ago" stays true
  const tasks = useInfiniteQuery({
    queryKey: taskKeys.list(filter, query, agentId),
    queryFn: ({ pageParam, signal }) => listTasks(filter, query, pageParam, signal, agentId),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    placeholderData: keepPreviousData, // no blank list while the next filter or search loads
  });
  const items = tasks.data?.pages.flatMap((p) => p.items);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {/* One scrollable row on phones instead of wrapping onto a second line. */}
        <div
          role="group"
          aria-label={t("filter")}
          className="-mx-4 flex max-w-[calc(100%+2rem)] gap-1 overflow-x-auto px-4 md:mx-0 md:max-w-none md:px-0"
        >
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              aria-pressed={filter === f}
              onClick={() => setFilter(f)}
              className={cn(
                "min-h-11 shrink-0 rounded-full px-3.5 text-sm whitespace-nowrap",
                filter === f ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent",
              )}
            >
              {t(`filters.${f}`)}
            </button>
          ))}
        </div>
        {!creating && (
          <Button onClick={() => setCreating(true)}>
            <Plus /> {t("new")}
          </Button>
        )}
      </div>
      {creating && <NewTaskForm onDone={() => setCreating(false)} />}
      <div className="flex flex-col gap-2 sm:flex-row">
        <select
          aria-label={t("agent")}
          value={agentId}
          onChange={(e) => setAgentId(e.target.value)}
          className="h-11 shrink-0 bg-background px-2 text-base md:text-sm card-frame"
          data-testid="tasks-agent"
        >
          <option value="">{t("allAgents")}</option>
          {shown.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
          {agentId && agents.data && !shown.some((a) => a.id === agentId) && <option value={agentId}>{t("otherAgent")}</option>}
        </select>
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            aria-label={t("search")}
            placeholder={t("search")}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="pl-12"
          />
        </div>
      </div>
      {tasks.isError && !tasks.data ? (
        <div role="alert" className="flex flex-col items-start gap-2 rounded-xl border p-4 text-sm">
          <p>{toMessage(tasks.error).message}</p>
          <Button variant="outline" size="sm" onClick={() => tasks.refetch()}>
            {tc("retry")}
          </Button>
        </div>
      ) : (
        <ul
          className={cn("divide-y divide-(--glass-line) overflow-hidden rounded-2xl bg-surface transition-opacity card-frame", tasks.isPlaceholderData && "opacity-60")}
          aria-busy={tasks.isFetching}
        >
          {tasks.isPending && (
            <li role="status" className="px-3 py-4">
              <span className="sr-only">{tc("loading")}</span>
              <SkeletonRows rows={6} avatar={false} />
            </li>
          )}
          {items?.map((task) => <TaskRow key={task.id} task={task} now={now} />)}
          {items?.length === 0 && (
            <li>
              <EmptyState
                title={query || filter !== "all" || agentId ? t("emptyFiltered") : t("empty")}
                hint={query || filter !== "all" || agentId ? undefined : t("emptyHint")}
               
              />
            </li>
          )}
        </ul>
      )}
      {tasks.hasNextPage && (
        <Button variant="outline" className="self-start" disabled={tasks.isFetchingNextPage} onClick={() => tasks.fetchNextPage()}>
          {t("more")}
        </Button>
      )}
    </div>
  );
}
