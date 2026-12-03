"use client";

import type { MemoryOpOut, MessageOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { Brain, Pencil, RotateCcw, Search, X } from "@/components/icons";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { cn } from "@/lib/utils";
import { chatKeys } from "@/lib/api/chat";
import { memoryKeys, undoLearned } from "@/lib/api/memories";

import { opLabel } from "./memory-ops";

const ICONS = { searching: Search, searched: Search, remembered: Brain, corrected: Pencil, forgot: X, other: Brain };

/** What the answer did with memory while it was written: «Ищу в памяти…», «Запомнил: … · Отменить». */
export function MemoryOpChips({ message }: { message: MessageOut }) {
  const ops = message.memory_used?.ops ?? [];
  if (ops.length === 0) return null;
  const running = message.status === "streaming";
  return (
    <ul className="flex flex-col items-start gap-1.5" data-testid="memory-ops">
      {ops.map((op, i) => (
        <OpChip key={op.id ?? `search-${i}`} op={op} running={running} chatId={message.conversation_id} />
      ))}
    </ul>
  );
}

function OpChip({ op, running, chatId }: { op: MemoryOpOut; running: boolean; chatId: string }) {
  const t = useTranslations("chat.memory.ops");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const label = opLabel(op, running);
  const Icon = ICONS[label];
  const undo = useMutation({
    mutationFn: () => undoLearned(op.undo!),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: chatKeys.messages(chatId) });
      void queryClient.invalidateQueries({ queryKey: memoryKeys.all });
    },
  });
  const undone = op.undone || undo.isSuccess;
  return (
    <li className="flex max-w-full flex-col gap-1" data-op={op.op} data-undone={undone || undefined}>
      <span className="inline-flex max-w-full items-center gap-1.5 bg-card px-2 py-1 text-xs text-muted-foreground pixel-frame">
        <Icon className="size-3.5 shrink-0" aria-hidden="true" />
        <span className={cn("min-w-0 truncate", undone && "line-through")}>
          {label === "searching" ? t("searching") : t(label, { title: op.title })}
        </span>
        {op.undo && !undone && (
          <button
            type="button"
            className="relative hit-area ml-1 inline-flex shrink-0 items-center gap-1 font-medium text-foreground underline-offset-2 hover:underline disabled:opacity-50"
            disabled={undo.isPending}
            onClick={() => undo.mutate()}
          >
            <RotateCcw className="size-3" aria-hidden="true" />
            {t("undo")}
          </button>
        )}
        {undone && <span className="shrink-0">· {t("undone")}</span>}
      </span>
      {undo.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(undo.error).message}
        </p>
      )}
    </li>
  );
}
