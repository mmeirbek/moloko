"use client";

import type { CheckpointOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { RotateCcw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { checkpointFiles, checkpointPatch, revertCheckpoint, taskCheckpoints, taskKeys } from "@/lib/api/agents";
import { cn } from "@/lib/utils";

type LineKind = "add" | "del" | "hunk" | "same";

/** A one-file patch as lines to show: git's header lines dropped (everything before the first
 *  hunk), so a removed line that itself starts with "--" is still a removed line. */
export function patchLines(patch: string): { kind: LineKind; text: string }[] {
  const out: { kind: LineKind; text: string }[] = [];
  let body = false;
  for (const text of patch.split("\n")) {
    if (text.startsWith("@@")) {
      body = true;
      out.push({ kind: "hunk", text });
    } else if (body) {
      out.push({ kind: text.startsWith("+") ? "add" : text.startsWith("-") ? "del" : "same", text });
    }
  }
  while (out.length && out[out.length - 1]!.kind === "same" && !out[out.length - 1]!.text) out.pop();
  return out;
}

const LINE_STYLE: Record<LineKind, string> = {
  add: "bg-grass/15",
  del: "bg-destructive/15",
  hunk: "text-sky",
  same: "",
};

function Patch({ taskId, checkpointId, path }: { taskId: string; checkpointId: string; path: string }) {
  const t = useTranslations("tasks.checkpoints");
  const patch = useQuery({
    queryKey: taskKeys.checkpointPatch(taskId, checkpointId, path),
    queryFn: ({ signal }) => checkpointPatch(taskId, checkpointId, path, signal),
  });
  if (!patch.data) return <p className="text-muted-foreground">{t("loading")}</p>;
  if (!patch.data.patch.trim()) return <p className="text-muted-foreground">{t("binary")}</p>;
  return (
    // Long lines scroll sideways inside the box, so the phone page itself never does.
    <div className="max-h-80 overflow-auto border bg-muted/30">
      <pre className="min-w-max font-mono text-[11px] leading-4">
        {patchLines(patch.data.patch).map((line, i) => (
          <div key={i} className={cn("px-1.5", LINE_STYLE[line.kind])}>
            {line.text || " "}
          </div>
        ))}
      </pre>
      {patch.data.truncated && <p className="px-1.5 text-muted-foreground">{t("truncated")}</p>}
    </div>
  );
}

function Files({ taskId, checkpoint }: { taskId: string; checkpoint: CheckpointOut }) {
  const t = useTranslations("tasks.checkpoints");
  const [open, setOpen] = useState<string | null>(null);
  const files = useQuery({
    queryKey: taskKeys.checkpointFiles(taskId, checkpoint.id),
    queryFn: ({ signal }) => checkpointFiles(taskId, checkpoint.id, signal),
  });
  if (files.isError) return <p className="text-destructive">{t("gone")}</p>;
  return (
    <ul className="flex flex-col gap-1">
      {(files.data ?? []).map((f) => (
        <li key={f.path} className="flex flex-col gap-1">
          <button
            type="button"
            className="flex min-w-0 items-baseline gap-1.5 text-left hover:underline"
            aria-expanded={open === f.path}
            onClick={() => setOpen(open === f.path ? null : f.path)}
          >
            <span className="w-3 shrink-0 font-mono text-muted-foreground">{f.status}</span>
            <span className="min-w-0 flex-1 break-all">{f.path}</span>
            {f.additions != null ? (
              <span className="shrink-0 tabular-nums">
                <span className="text-grass">+{f.additions}</span> <span className="text-destructive">−{f.deletions}</span>
              </span>
            ) : (
              <span className="shrink-0 text-muted-foreground">{t("binaryShort")}</span>
            )}
          </button>
          {open === f.path && <Patch taskId={taskId} checkpointId={checkpoint.id} path={f.path} />}
        </li>
      ))}
    </ul>
  );
}

/**
 * Git checkpoints of the task's folder (sprint 22): what each turn changed, file by file, and
 * a way back to any of them. Going back keeps the current state as a checkpoint of its own.
 */
export function TaskCheckpoints({ taskId, active }: { taskId: string; active: boolean }) {
  const t = useTranslations("tasks.checkpoints");
  const format = useFormatter();
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState<string | null>(null);
  const points = useQuery({ queryKey: taskKeys.checkpoints(taskId), queryFn: ({ signal }) => taskCheckpoints(taskId, signal) });
  const revert = useMutation({
    mutationFn: (checkpointId: string) => revertCheckpoint(taskId, checkpointId),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: taskKeys.all }),
  });
  const list = points.data ?? [];
  if (list.length === 0) return <p className="text-xs text-muted-foreground">{t("none")}</p>;
  return (
    <div className="flex flex-col gap-1.5 text-xs" data-testid="task-checkpoints">
      <ol className="flex flex-col gap-1">
        {list.map((point, i) => (
          <li key={point.id} className="flex flex-col gap-1">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                className="flex min-w-0 flex-1 items-baseline gap-1.5 text-left hover:underline"
                aria-expanded={open === point.id}
                onClick={() => setOpen(open === point.id ? null : point.id)}
              >
                <span className="font-medium">{t(`kind.${point.kind}` as "kind.turn", { n: i + 1 })}</span>
                <span className="min-w-0 truncate text-muted-foreground">
                  {t("files", { count: point.files_changed })} · <span className="text-grass">+{point.additions}</span>{" "}
                  <span className="text-destructive">−{point.deletions}</span> ·{" "}
                  {format.dateTime(new Date(point.created_at), { timeStyle: "short" })}
                </span>
              </button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 shrink-0 px-2"
                disabled={active || revert.isPending}
                title={active ? t("busy") : t("revert")}
                onClick={async () => {
                  if (await confirm({ title: t("revertConfirm"), confirmLabel: t("revert"), destructive: true })) revert.mutate(point.id);
                }}
              >
                <RotateCcw className="size-3.5" /> <span className="sr-only sm:not-sr-only">{t("revert")}</span>
              </Button>
            </div>
            {open === point.id && (
              <div className="border-l pl-3">
                <Files taskId={taskId} checkpoint={point} />
              </div>
            )}
          </li>
        ))}
      </ol>
      {active && <p className="text-muted-foreground">{t("busy")}</p>}
      {revert.isError && <p className="text-destructive">{toMessage(revert.error).message}</p>}
      {revert.isSuccess && <p className="text-muted-foreground">{t("reverted")}</p>}
    </div>
  );
}
