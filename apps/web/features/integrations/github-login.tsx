"use client";

import type { GitHubIntegrationOut } from "@moloko/shared-types";
import { useMutation } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { cancelGitHubLogin, putGitHubClientId, startGitHubLogin } from "@/lib/api/tooling";

import { githubLoginPhase } from "./github-state";

const NEW_OAUTH_APP = "https://github.com/settings/applications/new";

/** «Войти через GitHub»: one-time Client ID setup, then the device code to type on GitHub. */
export function GitHubLogin({ data, onChange }: { data: GitHubIntegrationOut | undefined; onChange: () => void }) {
  const t = useTranslations("integrations.github.login");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const uid = useId();
  const [clientId, setClientId] = useState("");
  const [copied, setCopied] = useState(false);
  const saveClient = useMutation({
    mutationFn: (value: string) => putGitHubClientId(value),
    onSuccess: () => {
      setClientId("");
      onChange();
    },
  });
  const start = useMutation({ mutationFn: startGitHubLogin, onSuccess: onChange });
  const cancel = useMutation({ mutationFn: cancelGitHubLogin, onSuccess: onChange });
  const phase = githubLoginPhase(data);
  const device = data?.device;
  const error = saveClient.error ?? start.error ?? cancel.error;

  async function copy(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      // no clipboard (plain http): the code is on screen to select by hand
    }
  }

  function submitClientId(e: FormEvent) {
    e.preventDefault();
    saveClient.mutate(clientId.trim());
  }

  if (phase === "connected") return null;
  return (
    <div className="flex flex-col gap-3" data-testid="github-login" data-phase={phase}>
      {phase === "setup" && (
        <form onSubmit={submitClientId} className="flex flex-col gap-2 bg-muted/40 p-3 text-sm pixel-frame">
          <p className="font-medium">{t("setupTitle")}</p>
          <ol className="list-decimal space-y-1 pl-5">
            <li>
              {t("setupStep1")}{" "}
              <a href={NEW_OAUTH_APP} target="_blank" rel="noopener noreferrer" className="underline">
                github.com/settings/applications/new
              </a>
            </li>
            <li>{t("setupStep2")}</li>
            <li>{t("setupStep3")}</li>
          </ol>
          <p className="text-xs text-muted-foreground">{t("setupNote")}</p>
          <Label htmlFor={`${uid}-client`}>Client ID</Label>
          <div className="flex flex-wrap gap-2">
            <Input
              id={`${uid}-client`}
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="Ov23li…"
              className="max-w-xs font-mono"
            />
            <Button type="submit" disabled={!clientId.trim() || saveClient.isPending}>
              {t("saveClientId")}
            </Button>
          </div>
        </form>
      )}

      {(phase === "ready" || phase === "ended") && (
        <div className="flex flex-col gap-2">
          {phase === "ended" && device && (
            <p role="alert" className="text-sm text-destructive">
              {device.status === "error" ? (device.error ?? t("failed")) : t(device.status === "denied" ? "denied" : "expired")}
            </p>
          )}
          <div>
            <Button type="button" onClick={() => start.mutate()} disabled={start.isPending}>
              {phase === "ended" ? t("again") : t("button")}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">{t("scopes")}</p>
          {data?.oauth_client_id_source === "saved" && (
            <button
              type="button"
              className="self-start text-xs text-muted-foreground underline"
              disabled={saveClient.isPending}
              onClick={() => saveClient.mutate("")}
            >
              {t("changeClientId", { id: data.oauth_client_id ?? "" })}
            </button>
          )}
        </div>
      )}

      {phase === "waiting" && device && (
        <div className="flex flex-col items-start gap-3 bg-muted/40 p-4 pixel-frame">
          <p className="text-sm">{t("enterCode")}</p>
          <output
            aria-label={t("codeLabel")}
            className="select-all font-mono text-3xl font-bold tracking-widest sm:text-4xl"
          >
            {device.user_code}
          </output>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={() => void copy(device.user_code)}>
              {copied ? t("copied") : t("copy")}
            </Button>
            <Button asChild>
              <a href={device.verification_uri} target="_blank" rel="noopener noreferrer">
                {t("open")}
              </a>
            </Button>
          </div>
          <p className="text-xs text-muted-foreground" role="status">
            {t("waiting", { time: format.dateTime(new Date(device.expires_at), { hour: "2-digit", minute: "2-digit" }) })}
          </p>
          <Button type="button" variant="ghost" size="sm" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
            {t("cancel")}
          </Button>
        </div>
      )}

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </div>
  );
}
