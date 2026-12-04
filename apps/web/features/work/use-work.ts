"use client";

import type { TaskOut } from "@moloko/shared-types";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useNow } from "next-intl";
import { useMemo } from "react";

import { chatPage, feedKeys, taskPage } from "@/lib/api/projects";
import { useRealtimeStore } from "@/lib/realtime/store";

import { feedWindow, groupWork } from "./work-list-model";

const ACTIVE = new Set(["queued", "running", "waiting", "waiting_approval"]);

/**
 * The owner's chats and tasks for the sidebar and the phone's «Работа» sheet: both lists page
 * by page (newest first), the favourites whatever their age, live task states from the store.
 */
export function useWork() {
  const chats = useInfiniteQuery({
    queryKey: feedKeys.chats,
    queryFn: ({ pageParam, signal }) => chatPage({ cursor: pageParam }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const tasks = useInfiniteQuery({
    queryKey: feedKeys.tasks,
    queryFn: ({ pageParam, signal }) => taskPage({ cursor: pageParam }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const starredChats = useQuery({
    queryKey: feedKeys.starredChats,
    queryFn: ({ signal }) => chatPage({ starred: true, limit: 100 }, signal),
  });
  const starredTasks = useQuery({
    queryKey: feedKeys.starredTasks,
    queryFn: ({ signal }) => taskPage({ starred: true, limit: 100 }, signal),
  });
  const live = useRealtimeStore((s) => s.tasks);
  const approvals = useRealtimeStore((s) => s.approvals);
  const now = useNow({ updateInterval: 60_000 });

  const view = useMemo(() => {
    const chatRows = chats.data?.pages.flatMap((p) => p.items) ?? [];
    const taskRows = tasks.data?.pages.flatMap((p) => p.items) ?? [];
    const listed = [...taskRows, ...(starredTasks.data?.items ?? [])];
    const known = new Set(listed.map((t) => t.id));
    // Live statuses; the star and the project are the list's (a live copy can be older).
    const fresh = (t: TaskOut): TaskOut => (live[t.id] ? { ...t, ...live[t.id], starred_at: t.starred_at, project_id: t.project_id } : t);
    // Parts the store knows (their approvals count for their task), and running work not on a page yet.
    const extra = Object.values(live).filter((t) => !known.has(t.id) && (t.parent_task_id || ACTIVE.has(t.status)));
    const groups = groupWork(
      [...listed.map(fresh), ...extra],
      [...chatRows, ...(starredChats.data?.items ?? [])],
      Object.values(approvals),
      now.getTime(),
    );
    const edge = (at: string | undefined, more: boolean) => ({ oldest: at ? Date.parse(at) : null, more });
    const window = feedWindow(
      edge(chatRows.at(-1)?.last_message_at, Boolean(chats.hasNextPage)),
      edge(taskRows.at(-1)?.created_at, Boolean(tasks.hasNextPage)),
    );
    return { ...groups, recent: groups.recent.filter((i) => Date.parse(i.at) >= window.cutoff), next: window.next };
  }, [chats.data, tasks.data, chats.hasNextPage, tasks.hasNextPage, starredChats.data, starredTasks.data, live, approvals, now]);

  const loadMore = () => {
    if (view.next === "chats") void chats.fetchNextPage();
    else if (view.next === "tasks") void tasks.fetchNextPage();
  };
  return {
    ...view,
    now,
    loading: chats.isPending || tasks.isPending,
    loadingMore: chats.isFetchingNextPage || tasks.isFetchingNextPage,
    error: (chats.isError && !chats.data ? chats.error : null) ?? (tasks.isError && !tasks.data ? tasks.error : null),
    retry: () => {
      void chats.refetch();
      void tasks.refetch();
    },
    loadMore,
  };
}

/** How many tasks wait for the owner (the phone's «Работа» button shows it). */
export function useWaitingCount(): number {
  return useWork().waiting.length;
}
