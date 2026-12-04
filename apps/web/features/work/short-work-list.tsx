"use client";

import type { TaskOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { ArrowRight } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { cn } from "@/lib/utils";

import { ChatRow, key, TaskIcon, useWork } from "./work-list";
import { shortWork, type WaitReason, type WorkState } from "./work-list-model";

const BADGE: Record<WorkState, string> = {
  waiting: "bg-amber-400/25 text-amber-900 dark:bg-amber-400/20 dark:text-amber-200",
  failed: "bg-destructive/15 text-destructive dark:bg-destructive/25 dark:text-red-300",
  active: "bg-sky/15 text-foreground dark:bg-sky/20",
};

/**
 * The phone's «Работа» sheet: one short list — what waits for the owner, what runs, recent —
 * each row with its state as a badge; the whole list is one tap away («Все задачи»).
 */
export function ShortWorkList({ onNavigate }: { onNavigate?: () => void }) {
  const t = useTranslations("work");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const work = useWork();
  const { tasks, chats } = work;
  const loading = tasks.isPending || chats.isPending;
  const failed = (tasks.isError && !tasks.data) || (chats.isError && !chats.data);
  const rows = shortWork(work);

  return (
    <section aria-label={t("listLabel")} className="flex flex-col" data-testid="work-list">
      {failed && (
        <div role="alert" className="flex flex-col items-start gap-2 px-3 pb-2 text-sm">
          <p>{toMessage(tasks.error ?? chats.error).message}</p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void tasks.refetch();
              void chats.refetch();
            }}
          >
            {tc("retry")}
          </Button>
        </div>
      )}
      {loading && (
        <div role="status" className="px-3 py-1.5">
          <span className="sr-only">{tc("loading")}</span>
          <SkeletonRows rows={4} />
        </div>
      )}
      {!loading && !failed && rows.length === 0 && <p className="px-3 py-1.5 text-sm text-muted-foreground">{t("empty")}</p>}
      <ul className="flex flex-col">
        {rows.map(({ item, state }) =>
          item.kind === "task" ? (
            <ShortTaskRow key={key(item)} task={item.task} reason={item.reason} state={state} onNavigate={onNavigate} />
          ) : (
            <ChatRow key={key(item)} chat={item.chat} onNavigate={onNavigate} />
          ),
        )}
      </ul>
      <Link
        href="/tasks"
        onClick={onNavigate}
        className="inline-flex min-h-11 items-center gap-1.5 self-start rounded-lg px-3 text-sm text-muted-foreground hover:text-foreground"
      >
        {t("allTasks")} <ArrowRight className="size-3.5" aria-hidden />
      </Link>
    </section>
  );
}

function ShortTaskRow({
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
  const pathname = usePathname();
  const href = `/tasks/${task.id}`;
  const current = pathname === href;
  // The badge is short; the full reason («нужно ваше одобрение») is in the tooltip and for screen readers.
  const detail = reason ? t(`reason.${reason}`) : undefined;
  return (
    <li>
      <Link
        href={href}
        onClick={onNavigate}
        aria-current={current ? "page" : undefined}
        title={detail ? `${task.title} — ${detail}` : task.title}
        data-testid="work-task"
        className={cn(
          "flex min-h-11 items-center gap-2 rounded-lg px-3 py-1.5",
          current ? "bg-primary text-primary-foreground" : "hover:bg-accent",
        )}
      >
        <span className="flex size-4 shrink-0 items-center justify-center [&_svg]:size-3.5">
          <TaskIcon status={task.status} reason={reason} />
        </span>
        <span className="min-w-0 flex-1 truncate text-sm">{task.title}</span>
        {state && (
          <span className={cn("shrink-0 rounded-md px-1.5 py-0.5 text-xs font-medium", BADGE[state])} data-testid="work-badge">
            {t(`badge.${state}`)}
            {detail && <span className="sr-only"> — {detail}</span>}
          </span>
        )}
      </Link>
    </li>
  );
}
