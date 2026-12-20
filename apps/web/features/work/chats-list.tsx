"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { useNow, useTranslations } from "next-intl";
import Link from "next/link";

import { SquarePen } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { chatPage, feedKeys } from "@/lib/api/projects";

import { ChatRow, Group, More } from "./work-list";
import { byDate, type WorkItem } from "./work-list-model";

/** «Чаты»: every chat, newest first, by date; more loads as the list is scrolled. */
export function ChatsList() {
  const t = useTranslations("work");
  const tp = useTranslations("pages.chats");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const now = useNow({ updateInterval: 60_000 });
  const chats = useInfiniteQuery({
    queryKey: feedKeys.chats,
    queryFn: ({ pageParam, signal }) => chatPage({ cursor: pageParam }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const items: WorkItem[] = (chats.data?.pages.flatMap((p) => p.items) ?? []).map((chat) => ({ kind: "chat", chat, at: chat.last_message_at }));
  return (
    <div className="surface flex flex-col gap-4 px-2 py-3" data-testid="chats-page">
      {chats.isPending && <SkeletonRows rows={6} className="px-3" />}
      {chats.error && !chats.data && (
        <div role="alert" className="flex flex-col items-start gap-2 px-3 text-sm">
          <p>{toMessage(chats.error).message}</p>
          <Button variant="outline" size="sm" onClick={() => chats.refetch()}>
            {tc("retry")}
          </Button>
        </div>
      )}
      {chats.data && items.length === 0 && (
        <EmptyState
          bare
          title={tp("empty")}
          hint={tp("emptyHint")}
          action={
            <Button asChild>
              <Link href="/chat/new">
                <SquarePen /> {t("new")}
              </Link>
            </Button>
          }
        />
      )}
      {byDate(items, now).map((g) => (
        <Group key={g.bucket} title={t(`dates.${g.bucket}`)} testId={`chats-${g.bucket}`}>
          {g.items.map((item) => item.kind === "chat" && <ChatRow key={item.chat.id} chat={item.chat} />)}
        </Group>
      ))}
      {chats.hasNextPage && <More onMore={() => void chats.fetchNextPage()} busy={chats.isFetchingNextPage} />}
    </div>
  );
}
