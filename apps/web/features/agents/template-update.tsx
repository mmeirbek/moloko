"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { RefreshCw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { useToolTitle } from "@/features/integrations/use-tool-title";
import {
  agentKeys,
  applyAgentTemplateUpdate,
  declineAgentTemplateUpdate,
  getAgentTemplateUpdate,
} from "@/lib/api/agents";

/**
 * «Шаблон обновился»: the agent's built-in template has new tools or instructions. The owner
 * sees exactly what changes and either takes them or keeps the agent as it is.
 */
export function TemplateUpdateNotice({
  agentId,
  onApplied,
}: {
  agentId: string;
  onApplied: () => void;
}) {
  const t = useTranslations("agents.templateUpdate");
  const tc = useTranslations("common");
  const locale = useLocale();
  const toMessage = useErrorMessage();
  const toolTitle = useToolTitle();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const update = useQuery({
    queryKey: agentKeys.templateUpdate(agentId, locale),
    queryFn: ({ signal }) => getAgentTemplateUpdate(agentId, locale, signal),
  });
  const done = () => {
    setOpen(false);
    void queryClient.invalidateQueries({ queryKey: agentKeys.all });
  };
  const version = update.data?.version ?? "";
  const apply = useMutation({
    mutationFn: () => applyAgentTemplateUpdate(agentId, version),
    onSuccess: (agent) => {
      // The form remounts from this, not from a refetch that may not be back yet.
      queryClient.setQueryData(agentKeys.detail(agentId), agent);
      done();
      onApplied();
    },
    onError: () => void update.refetch(),
  });
  const decline = useMutation({
    mutationFn: () => declineAgentTemplateUpdate(agentId, version),
    onSuccess: done,
    onError: () => void update.refetch(),
  });

  const diff = update.data;
  if (!diff?.available) return null;
  const name = (tool: string) =>
    toolTitle({ name: tool, title: tool, source: "builtin" });
  const error = apply.error ?? decline.error;
  const pending = apply.isPending || decline.isPending;

  return (
    <>
      <div
        role="status"
        className="flex flex-col items-start gap-2 rounded-xl border border-primary/50 p-3 text-sm sm:flex-row sm:items-center sm:justify-between"
        data-testid="template-update"
      >
        <span>{t("notice", { template: diff.template_name ?? "" })}</span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            apply.reset();
            decline.reset();
            setOpen(true);
          }}
        >
          <RefreshCw /> {t("review")}
        </Button>
      </div>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        labelledBy="template-update-title"
      >
        <div className="flex max-h-[85dvh] flex-col gap-4 overflow-y-auto p-5">
          <p id="template-update-title" className="font-semibold text-lg">
            {t("title", { template: diff.template_name ?? "" })}
          </p>
          {diff.tools_added.length > 0 && (
            <ToolList
              title={t("toolsAdded")}
              tools={diff.tools_added.map(name)}
            />
          )}
          {diff.tools_removed.length > 0 && (
            <ToolList
              title={t("toolsRemoved")}
              tools={diff.tools_removed.map(name)}
            />
          )}
          {diff.prompt_changed && (
            <details className="text-sm">
              <summary className="cursor-pointer font-medium">
                {t("promptChanged")}
              </summary>
              <p className="mt-2 whitespace-pre-wrap break-words text-muted-foreground">
                {diff.system_prompt}
              </p>
            </details>
          )}
          <p className="text-sm text-muted-foreground">{t("kept")}</p>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {toMessage(error).message}
            </p>
          )}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button
              type="button"
              variant="outline"
              onClick={() => setOpen(false)}
            >
              {tc("cancel")}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={pending}
              onClick={() => decline.mutate()}
            >
              {t("decline")}
            </Button>
            <Button
              type="button"
              disabled={pending}
              onClick={() => apply.mutate()}
              data-testid="template-update-apply"
            >
              <RefreshCw /> {t("apply")}
            </Button>
          </div>
        </div>
      </Dialog>
    </>
  );
}

function ToolList({ title, tools }: { title: string; tools: string[] }) {
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p className="font-medium">{title}</p>
      <ul className="list-inside list-disc text-muted-foreground">
        {tools.map((tool) => (
          <li key={tool} className="break-words">
            {tool}
          </li>
        ))}
      </ul>
    </div>
  );
}
