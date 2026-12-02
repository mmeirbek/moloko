"use client";

import type { ClaudeCodeStatusOut, ProviderOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { Check, Copy, LogOut, RefreshCw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { modelKeys } from "@/lib/api/chat";
import {
  checkClaudeCode,
  claudeCodeStatus,
  createProvider,
  logoutClaudeCode,
  providerKeys,
  syncModels,
} from "@/lib/api/providers";

import { claudeCodeView } from "./claude-code-state";

const TONE = { ok: "text-grass", muted: "text-muted-foreground", bad: "text-destructive" } as const;

/**
 * Claude Code with the owner's Claude subscription (issue #63). The sign-in happens on the
 * server with Anthropic's own flow (moloko never sees the credential); here: its state, the
 * command, a real check, signing out, and «Подключить», which adds the plan's models.
 */
export function ClaudeCodeCard({ providers }: { providers: ProviderOut[] | undefined }) {
  const t = useTranslations("settings.claudeCode");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: providerKeys.claudeCode, queryFn: ({ signal }) => claudeCodeStatus(signal) });
  const [copied, setCopied] = useState(false);
  const [added, setAdded] = useState<number | null>(null);
  const existing = (providers ?? []).find((p) => p.kind === "claude_code");
  const show = (next: ClaudeCodeStatusOut) => queryClient.setQueryData(providerKeys.claudeCode, next);
  const check = useMutation({ mutationFn: checkClaudeCode, onSuccess: show });
  const logout = useMutation({ mutationFn: logoutClaudeCode, onSuccess: show });
  const connect = useMutation({
    mutationFn: async () => {
      const provider = existing ?? (await createProvider({ kind: "claude_code", name: "Claude Code" }));
      return syncModels(provider.id);
    },
    onSuccess: (result) => {
      setAdded(result.total);
      void queryClient.invalidateQueries({ queryKey: providerKeys.list });
      void queryClient.invalidateQueries({ queryKey: providerKeys.models });
      void queryClient.invalidateQueries({ queryKey: modelKeys.picker });
    },
  });
  const s = status.data;
  if (!s) return null;
  const view = claudeCodeView(s.state);
  const error = connect.error ?? check.error ?? logout.error;

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      // no clipboard (http, old browser): the command is on screen to select
    }
  }

  async function signOut() {
    if (await confirm({ title: t("logoutConfirm"), description: t("logoutHint"), confirmLabel: t("logout"), destructive: true }))
      logout.mutate();
  }

  return (
    <Card data-testid="claude-code-card">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        <div role="status" className="flex flex-col gap-0.5">
          <p className={`inline-flex flex-wrap items-center gap-1.5 ${TONE[view.tone]}`}>
            {view.tone === "ok" && <Check className="size-4" />}
            {t(`state.${view.label}`)}
            {s.version && <span className="text-xs text-muted-foreground">· {s.version}</span>}
          </p>
          {s.error && view.tone === "bad" && <p className="text-xs break-words text-muted-foreground">{s.error}</p>}
          {s.checked_at && (
            <p className="text-xs text-muted-foreground">
              {t("checkedAt", { when: format.dateTime(new Date(s.checked_at), { dateStyle: "medium", timeStyle: "short" }) })}
            </p>
          )}
        </div>
        {view.showSteps && (
          <ol className="flex list-decimal flex-col gap-2 pl-5">
            <li className="flex flex-col gap-1.5">
              {t("step1")}
              <span className="flex flex-wrap items-center gap-2">
                <code className="min-w-0 flex-1 overflow-x-auto rounded bg-muted px-2 py-1 font-mono text-xs whitespace-nowrap" data-testid="claude-code-login-command">
                  {s.login_command}
                </code>
                <Button type="button" size="sm" variant="ghost" onClick={() => void copy(s.login_command)}>
                  {copied ? <Check /> : <Copy />} {copied ? t("copied") : t("copy")}
                </Button>
              </span>
            </li>
            <li>{t("step2")}</li>
            <li>{t("step3")}</li>
          </ol>
        )}
        {s.state !== "off" && (
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => void status.refetch()} disabled={status.isFetching}>
              <RefreshCw /> {t("refreshState")}
            </Button>
            {view.canCheck && (
              <Button type="button" variant="outline" size="sm" onClick={() => check.mutate()} disabled={check.isPending}>
                {check.isPending ? t("checking") : t("check")}
              </Button>
            )}
            <Button type="button" size="sm" onClick={() => connect.mutate()} disabled={!view.canConnect || connect.isPending}>
              {connect.isPending ? t("connecting") : existing ? t("refresh") : t("connect")}
            </Button>
            {view.canLogout && (
              <Button type="button" variant="ghost" size="sm" onClick={() => void signOut()} disabled={logout.isPending}>
                <LogOut /> {t("logout")}
              </Button>
            )}
            {existing && <span className="text-xs text-grass">{t("connected")}</span>}
            {added !== null && (
              <span role="status" className="text-xs text-muted-foreground">
                {t("added", { count: added })}
              </span>
            )}
          </div>
        )}
        {error && (
          <p role="alert" className="text-xs text-destructive">
            {toMessage(error).message}
          </p>
        )}
        <p className="text-xs text-muted-foreground">{t("caution")}</p>
      </CardContent>
    </Card>
  );
}
