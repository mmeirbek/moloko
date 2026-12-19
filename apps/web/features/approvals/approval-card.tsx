"use client";

import type { ApprovalOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { Ban, Check, ShieldAlert, ShieldCheck, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { agentKeys, taskKeys } from "@/lib/api/agents";
import { approveAlways, getApprovalArgs, resolveApproval } from "@/lib/api/tooling";
import { useNow } from "@/lib/hooks";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

import { consequencesText, opKey, opParams, reasonKey } from "./approval-text";
import { useStandingWhat } from "./standing-text";
import { minutesLeft } from "./time-left";

const CATEGORY_TONE: Record<string, string> = {
  read: "bg-muted text-muted-foreground",
  write: "bg-sky/15 text-sky",
  sensitive: "bg-destructive/15 text-destructive",
};

export function CategoryBadge({ category }: { category: string }) {
  const t = useTranslations("tools.categories");
  return (
    <span className={cn("px-2 py-0.5 text-xs font-medium", CATEGORY_TONE[category])}>
      {t(category as "read")}
    </span>
  );
}

/** Spec 15.4: who asks, for which task, exactly what, what it touches and what happens. */
export function ApprovalCard({ approval, compact = false }: { approval: ApprovalOut; compact?: boolean }) {
  const t = useTranslations("approvals");
  const locale = useLocale();
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const task = useRealtimeStore((s) => s.tasks[approval.task_id]);
  const now = useNow(30_000);
  const standingWhat = useStandingWhat();
  const act = useMutation({
    mutationFn: (action: "approve" | "always" | "reject" | "cancel-task") =>
      action === "always" ? approveAlways(approval.id) : resolveApproval(approval.id, action),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      void queryClient.invalidateQueries({ queryKey: agentKeys.all });
    },
  });
  const pending = approval.status === "pending";
  const left = minutesLeft(approval.expires_at, now);
  const params = opParams(approval);
  const op = params ? opKey(approval.tool_name, params) : null;
  const summary = op ? t(`ops.${op}.summary` as "ops.fs_write.summary", params!) : approval.summary;
  const consequences = consequencesText(
    approval,
    op ? t(`ops.${op}.consequences` as "ops.fs_write.consequences") : null,
    locale,
  );
  const why = reasonKey(approval);
  // «Одобрить и больше не спрашивать»: what this agent could then do without asking.
  const alwaysWhat = approval.always ? standingWhat(approval.tool_name, approval.always) : null;
  const reason = why ? t(`reasons.${why}`) : approval.reason;

  return (
    <article
      className={cn("flex flex-col gap-3 rounded-2xl bg-surface p-4 pixel-frame", pending && "[--frame-color:var(--color-amber-400)]")}
      data-approval-id={approval.id}
      tabIndex={-1}
      aria-label={t("label", { action: summary })}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2">
          <ShieldAlert className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden />
          <div className="min-w-0">
            <p className="font-medium break-words">{summary}</p>
            <p className="text-xs text-muted-foreground">
              {t("requestedBy", { agent: approval.agent_name ?? "—" })}
              {task && (
                <>
                  {" · "}
                  <Link href={`/tasks/${task.id}`} className="underline-offset-2 hover:underline">
                    {task.title}
                  </Link>
                </>
              )}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <CategoryBadge category={approval.category} />
          {!pending && (
            <span className="text-xs text-muted-foreground">{t(`status.${approval.status as "approved"}`)}</span>
          )}
        </div>
      </header>
      {!compact && (
        <dl className="grid gap-2 text-sm sm:grid-cols-[10rem_1fr]">
          <dt className="text-muted-foreground">{t("tool")}</dt>
          <dd className="font-mono text-xs break-all">{approval.tool_name}</dd>
          {approval.resources.length > 0 && (
            <>
              <dt className="text-muted-foreground">{t("resources")}</dt>
              <dd className="break-all">{approval.resources.join(", ")}</dd>
            </>
          )}
          {consequences && (
            <>
              <dt className="text-muted-foreground">{t("consequences")}</dt>
              <dd>{consequences}</dd>
            </>
          )}
          <dt className="text-muted-foreground">{t("why")}</dt>
          <dd>{reason}</dd>
        </dl>
      )}
      <ExactArgs approval={approval} />
      {pending && (
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => act.mutate("approve")} disabled={act.isPending}>
            <Check /> {t("approve")}
          </Button>
          {alwaysWhat && (
            <Button
              size="sm"
              variant="outline"
              disabled={act.isPending}
              onClick={async () => {
                const agent = approval.agent_name ?? "—";
                if (
                  await confirm({
                    title: t("always.confirm", { agent, what: alwaysWhat }),
                    description: t("always.confirmHint"),
                    confirmLabel: t("always.button"),
                  })
                )
                  act.mutate("always");
              }}
            >
              <ShieldCheck /> {t("always.button")}
            </Button>
          )}
          <Button size="sm" variant="outline" onClick={() => act.mutate("reject")} disabled={act.isPending}>
            <X /> {t("reject")}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            className="text-destructive"
            disabled={act.isPending}
            onClick={async () => {
              if (await confirm({ title: t("cancelConfirm"), confirmLabel: t("cancelTask"), destructive: true }))
                act.mutate("cancel-task");
            }}
          >
            <Ban /> {t("cancelTask")}
          </Button>
          <span className="ml-auto text-xs text-muted-foreground">{t("expiresIn", { minutes: left })}</span>
        </div>
      )}
      {pending && (
        <p className="text-xs text-muted-foreground">
          {t("onlyThis")}
          {alwaysWhat && ` ${t("always.hint", { what: alwaysWhat })}`}
        </p>
      )}
      {act.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(act.error).message}
        </p>
      )}
    </article>
  );
}

/** The arguments the approval is bound to. Long ones come shortened; the owner can load them whole. */
function ExactArgs({ approval }: { approval: ApprovalOut }) {
  const t = useTranslations("approvals");
  const toMessage = useErrorMessage();
  const [whole, setWhole] = useState(false);
  const full = useQuery({
    queryKey: ["approvals", "args", approval.id],
    queryFn: ({ signal }) => getApprovalArgs(approval.id, signal),
    enabled: whole,
    staleTime: Infinity,
  });
  return (
    <div className="flex flex-col gap-2 text-sm">
      {approval.args_shortened && !full.data && (
        <p className="flex flex-wrap items-center gap-2 text-xs text-amber-700 dark:text-amber-300">
          {t("argsShortened")}
          <Button size="sm" variant="outline" disabled={full.isFetching} onClick={() => setWhole(true)}>
            {t("showWholeArgs")}
          </Button>
        </p>
      )}
      {full.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(full.error).message}
        </p>
      )}
      <details open={whole}>
        <summary className="cursor-pointer text-muted-foreground pointer-coarse:py-2">{t("exactArgs")}</summary>
        <pre className="mt-2 max-h-64 overflow-auto bg-muted p-3 text-xs whitespace-pre-wrap break-all">
          {JSON.stringify(full.data?.args ?? approval.args, null, 2)}
        </pre>
      </details>
    </div>
  );
}
