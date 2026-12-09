"use client";

import type { ApprovalOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { ListChecks } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { agentKeys, taskKeys } from "@/lib/api/agents";
import { approveAll } from "@/lib/api/tooling";
import { cn } from "@/lib/utils";

/**
 * «Одобрить всё»: approves, each once, exactly the requests on the owner's screen. With one
 * request its own card is enough, so the button shows from two. The result stays visible after
 * the list empties; the list itself refreshes from the backend (events and the refetch).
 */
export function ApproveAllButton({ pending, className }: { pending: ApprovalOut[]; className?: string }) {
  const t = useTranslations("approvals.all");
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const run = useMutation({
    mutationFn: approveAll,
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      void queryClient.invalidateQueries({ queryKey: agentKeys.all });
    },
  });
  const result = run.data;
  if (pending.length < 2 && !result && !run.error) return null;

  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      {pending.length >= 2 && (
        <Button
          size="sm"
          disabled={run.isPending}
          onClick={async () => {
            const ids = pending.map((a) => a.id);
            const ok = await confirm({
              title: t("confirm", { count: ids.length }),
              description: t("confirmHint"),
              confirmLabel: t("button", { count: ids.length }),
            });
            if (ok) run.mutate(ids);
          }}
        >
          <ListChecks /> {t("button", { count: pending.length })}
        </Button>
      )}
      {result && !run.isPending && (
        <p role="status" className={cn("text-xs", result.failed > 0 ? "text-destructive" : "text-muted-foreground")}>
          {t("result", { approved: result.approved })}
          {result.skipped > 0 && ` ${t("skipped", { count: result.skipped })}`}
          {result.failed > 0 && ` ${t("failed", { count: result.failed })}`}
        </p>
      )}
      {run.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(run.error).message}
        </p>
      )}
    </div>
  );
}
