"use client";

import type { ConversationOut, TaskOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { AlertTriangle, Check, Loader2, MessageSquare, ShieldAlert, Star, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { SkeletonRows } from "@/components/ui/skeleton";
import { AgentAvatar } from "@/features/agents/agent-avatar";
import { taskBadge } from "@/features/agents/status-badge";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { useChatTitle } from "@/features/chat/chat-title";
import { MoveDialog } from "@/features/projects/move-dialog";
import { chatKeys, deleteChat } from "@/lib/api/chat";
import { taskHref } from "@/lib/routes";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

import { RowMenu } from "./row-menu";
import { useWork } from "./use-work";
import { byDate, workState, type WaitReason, type WorkItem, type WorkState } from "./work-list-model";

const chatPath = (id: string) => `/chat/${id}`;

export { useWaitingCount } from "./use-work";

const BADGE: Record<WorkState, string> = {
  waiting: "bg-amber-400/25 text-amber-900 dark:bg-amber-400/20 dark:text-amber-200",
  failed: "bg-destructive/15 text-destructive dark:bg-destructive/25 dark:text-red-300",
  active: "bg-sky/15 text-foreground dark:bg-sky/20",
};

/**
 * The owner's chats and tasks in one scrollable list, like ChatGPT's and Claude's sidebar:
 * «Ждут вас» and «В работе» on top with their badges, then «Избранное», then the rest by date
 * («Сегодня / Вчера / 7 дней / 30 дней / Раньше»); more comes as the list is scrolled.
 * The same list is the desktop sidebar and the phone's «Работа» sheet.
 */
export function WorkList({ onNavigate, className }: { onNavigate?: () => void; className?: string }) {
  const t = useTranslations("work");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const work = useWork();
  const { starred, waiting, active, recent, loading, error } = work;
  const groups = byDate(recent, work.now);
  const empty = !loading && !error && [starred, waiting, active, recent].every((g) => g.length === 0);

  return (
    <div className={cn("flex flex-col gap-4", className)} data-testid="work-list">
      {error && (
        <div role="alert" className="flex flex-col items-start gap-2 px-3 text-sm">
          <p>{toMessage(error).message}</p>
          <Button variant="outline" size="sm" onClick={work.retry}>
            {tc("retry")}
          </Button>
        </div>
      )}
      {waiting.length > 0 && (
        <Group title={t("waiting")} count={waiting.length} testId="work-waiting" accent>
          {waiting.map((item) => (
            <Row key={key(item)} item={item} state={workState(item, "waiting")} onNavigate={onNavigate} />
          ))}
        </Group>
      )}
      {active.length > 0 && (
        <Group title={t("active")} count={active.length} testId="work-active">
          {active.map((item) => (
            <Row key={key(item)} item={item} state="active" onNavigate={onNavigate} />
          ))}
        </Group>
      )}
      {starred.length > 0 && (
        <Group title={t("starred")} testId="work-starred" icon={<Star className="size-3" aria-hidden />}>
          {starred.map((item) => (
            <Row key={key(item)} item={item} onNavigate={onNavigate} />
          ))}
        </Group>
      )}
      {loading && (
        <div role="status" className="px-3 py-1.5">
          <span className="sr-only">{tc("loading")}</span>
          <SkeletonRows rows={6} />
        </div>
      )}
      {empty && <p className="px-3 py-1.5 text-sm text-muted-foreground">{t("empty")}</p>}
      {groups.map((g) => (
        <Group key={g.bucket} title={t(`dates.${g.bucket}`)} testId={`work-${g.bucket}`}>
          {g.items.map((item) => (
            <Row key={key(item)} item={item} onNavigate={onNavigate} />
          ))}
        </Group>
      ))}
      {work.next && !loading && <More onMore={work.loadMore} busy={work.loadingMore} />}
    </div>
  );
}

/** Loads the next page when it scrolls into view; a button for keyboards and old browsers. */
function More({ onMore, busy }: { onMore: () => void; busy: boolean }) {
  const t = useTranslations("work");
  const ref = useRef<HTMLButtonElement>(null);
  const latest = useRef(onMore);
  useEffect(() => {
    latest.current = onMore;
  });
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const seen = new IntersectionObserver((entries) => entries.some((e) => e.isIntersecting) && latest.current(), {
      rootMargin: "200px",
    });
    seen.observe(el);
    return () => seen.disconnect();
  }, []);
  return (
    <button
      ref={ref}
      type="button"
      onClick={onMore}
      disabled={busy}
      className="mx-3 inline-flex min-h-9 items-center gap-1.5 self-start text-xs text-muted-foreground hover:text-foreground"
      data-testid="work-more"
    >
      {busy && <Loader2 className="size-3 animate-spin" aria-hidden />}
      {busy ? t("loadingMore") : t("loadMore")}
    </button>
  );
}

const key = (item: WorkItem) => (item.kind === "task" ? `t:${item.task.id}` : `c:${item.chat.id}`);

function Group({
  title,
  count,
  accent,
  icon,
  testId,
  children,
}: {
  title: string;
  count?: number;
  accent?: boolean;
  icon?: ReactNode;
  testId: string;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col" data-testid={testId} aria-label={title}>
      <h2
        className={cn(
          "flex items-center gap-1.5 px-3 pb-1 text-xs font-medium",
          accent ? "text-amber-700 dark:text-amber-300" : "text-muted-foreground",
        )}
      >
        {icon}
        {title}
        {count !== undefined && <span className="tabular-nums">{count}</span>}
      </h2>
      <ul className="flex flex-col gap-0.5">{children}</ul>
    </section>
  );
}

function Row({ item, state, onNavigate }: { item: WorkItem; state?: WorkState; onNavigate?: () => void }) {
  return item.kind === "task" ? (
    <TaskRow task={item.task} reason={item.reason} state={state} onNavigate={onNavigate} />
  ) : (
    <ChatRow chat={item.chat} onNavigate={onNavigate} />
  );
}

export function TaskIcon({ status, reason }: { status: string; reason?: WaitReason }) {
  if (reason === "approval") return <ShieldAlert className="size-3 shrink-0 text-amber-600 dark:text-amber-300" aria-hidden />;
  if (reason === "question") return <MessageSquare className="size-3 shrink-0 text-amber-600 dark:text-amber-300" aria-hidden />;
  if (status === "failed") return <AlertTriangle className="size-3 shrink-0 text-destructive" aria-hidden />;
  if (status === "cancelled") return <X className="size-3 shrink-0 text-muted-foreground" aria-hidden />;
  if (status === "completed") return <Check className="size-3 shrink-0 text-grass" aria-hidden />;
  return <Loader2 className={cn("size-3 shrink-0 text-sky", status === "running" && "animate-spin")} aria-hidden />;
}

function TaskRow({
  task,
  reason,
  state,
  onNavigate,
}: {
  task: TaskOut;
  reason?: WaitReason;
  state?: WorkState;
  onNavigate?: () => void;
}) {
  const t = useTranslations("work");
  const tStatus = useTranslations("status");
  const pathname = usePathname();
  const [moving, setMoving] = useState(false);
  const agent = useRealtimeStore((s) => (task.agent_id ? s.agents[task.agent_id] : undefined));
  const href = taskHref(task.id);
  const current = pathname === href;
  const statusKey = taskBadge(task) as Parameters<typeof tStatus>[0];
  const status = reason ? t(`reason.${reason}`) : tStatus.has(statusKey) ? tStatus(statusKey) : task.status;
  const meta = agent ? `${agent.name} · ${status}` : status;
  return (
    <li className={cn("group relative flex items-center rounded-lg", current ? "bg-primary text-primary-foreground" : "hover:bg-accent")}>
      <Link
        href={href}
        onClick={onNavigate}
        aria-current={current ? "page" : undefined}
        title={`${task.title} — ${meta}`}
        data-testid="work-task"
        className="flex min-w-0 flex-1 items-center gap-2 py-1.5 pl-3 [@media(hover:hover)]:pr-2 pointer-coarse:min-h-11"
      >
        <span className="relative shrink-0">
          {/* working: a soft ring breathes around the face */}
          {task.status === "running" && (
            <span aria-hidden className="absolute -inset-1 rounded-full ring-2 ring-sky/50 motion-safe:animate-pulse" />
          )}
          {/* feelings for what is going on; finished work stays calm (a long list would never stop moving) */}
          <AgentAvatar agentId={task.agent_id} size={22} status={task.status === "completed" ? null : task.status} />
          <span className="absolute -right-1 -bottom-1 flex rounded-full bg-card p-px">
            <TaskIcon status={task.status} reason={reason} />
          </span>
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm">{task.title}</span>
          {!state && (
            <span className={cn("truncate text-xs", current ? "text-primary-foreground/80" : "text-muted-foreground")}>{meta}</span>
          )}
        </span>
        {state && (
          <span className={cn("shrink-0 rounded-md px-1.5 py-0.5 text-xs font-medium", BADGE[state])} data-testid="work-badge">
            {t(`badge.${state}`)}
            <span className="sr-only"> — {meta}</span>
          </span>
        )}
      </Link>
      <RowMenu
        item={{ kind: "task", id: task.id }}
        title={task.title}
        starred={Boolean(task.starred_at)}
        current={current}
        onMove={() => setMoving(true)}
      />
      {moving && (
        <MoveDialog item={{ kind: "task", id: task.id }} title={task.title} projectId={task.project_id} onClose={() => setMoving(false)} />
      )}
    </li>
  );
}

function ChatRow({ chat, onNavigate }: { chat: ConversationOut; onNavigate?: () => void }) {
  const t = useTranslations("chat");
  const tc = useTranslations("common");
  const confirm = useConfirm();
  const chatTitle = useChatTitle();
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [moving, setMoving] = useState(false);
  const remove = useMutation({
    mutationFn: deleteChat,
    onSuccess: (_, id) => {
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      if (pathname === chatPath(id)) router.push("/chat/new");
    },
  });
  const href = chatPath(chat.id);
  const current = pathname === href;
  const title = chatTitle(chat.title);
  return (
    <li className={cn("group relative flex items-center rounded-lg", current ? "bg-primary text-primary-foreground" : "hover:bg-accent")}>
      <Link
        href={href}
        onClick={onNavigate}
        aria-current={current ? "page" : undefined}
        title={title}
        data-testid="work-chat"
        className="flex min-w-0 flex-1 items-center gap-2 py-1.5 pl-3 [@media(hover:hover)]:pr-2 pointer-coarse:min-h-11 pointer-coarse:py-2.5"
      >
        <span className="truncate text-sm">{title}</span>
      </Link>
      <RowMenu
        item={{ kind: "chat", id: chat.id }}
        title={title}
        starred={Boolean(chat.starred_at)}
        current={current}
        onMove={() => setMoving(true)}
        onDelete={async () => {
          if (await confirm({ title: t("confirmDelete"), confirmLabel: tc("delete"), destructive: true })) remove.mutate(chat.id);
        }}
      />
      {moving && <MoveDialog item={{ kind: "chat", id: chat.id }} title={title} projectId={chat.project_id} onClose={() => setMoving(false)} />}
    </li>
  );
}
