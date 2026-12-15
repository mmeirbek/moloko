"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { getGitHub, putGitHub, testGitHub, toolingKeys } from "@/lib/api/tooling";

import { GitHubLogin } from "./github-login";
import { reposToSave } from "./github-state";

const POLL_MS = 3000; // while the owner types the code on GitHub; the worker does the polling

export function GitHubSection() {
  const t = useTranslations("integrations.github");
  const format = useFormatter();
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const github = useQuery({
    queryKey: toolingKeys.github,
    queryFn: ({ signal }) => getGitHub(signal),
    refetchInterval: (query) => (query.state.data?.device?.status === "pending" ? POLL_MS : false),
  });
  const [token, setToken] = useState("");
  const [repos, setRepos] = useState<string | null>(null);
  const [all, setAll] = useState<boolean | null>(null);
  const data = github.data;
  const savedRepos = data?.allowed_repos ?? [];
  const reposText = repos ?? savedRepos.join("\n");
  const allRepos = all ?? savedRepos.length === 0;
  const toSave = reposToSave(allRepos, reposText);
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: toolingKeys.github });
    void queryClient.invalidateQueries({ queryKey: toolingKeys.tools });
    void queryClient.invalidateQueries({ queryKey: toolingKeys.status });
  };
  const done = () => {
    setToken("");
    setRepos(null);
    setAll(null);
    refresh();
  };
  const save = useMutation({
    mutationFn: () => putGitHub({ ...(token ? { token } : {}), allowed_repos: toSave ?? [] }),
    onSuccess: done,
  });
  const disconnect = useMutation({ mutationFn: () => putGitHub({ clear_token: true }), onSuccess: done });
  // Testing checks the saved token: it must not wipe what is typed but not saved yet.
  const test = useMutation({ mutationFn: testGitHub, onSuccess: refresh });
  const error = save.error ?? disconnect.error ?? test.error;
  const oauth = data?.auth_method === "oauth";

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  async function signOut() {
    const ok = await confirm({
      title: oauth ? t("logoutConfirm") : t("disconnectConfirm"),
      description: oauth ? t("logoutHint") : undefined,
      confirmLabel: oauth ? t("logout") : t("disconnect"),
      destructive: true,
    });
    if (ok) disconnect.mutate();
  }

  return (
    <Card id="github">
      <CardHeader>
        <CardTitle>GitHub</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {data?.connected ? (
          <div className="flex flex-wrap items-center gap-3">
            {data.avatar_url && (
              // eslint-disable-next-line @next/next/no-img-element -- a small remote avatar
              <img src={data.avatar_url} alt="" width={40} height={40} className="size-10 rounded-full" />
            )}
            <p className="text-sm" role="status">
              {data.status === "error"
                ? t("error", { error: data.last_error ?? "" })
                : oauth
                  ? t("connectedOAuth", { login: data.login ?? "?" })
                  : t("connected", { login: data.login ?? "?", hint: data.token_hint ?? "" })}
            </p>
            {data.expires_at && (
              <p className="w-full text-xs text-muted-foreground">
                {t(data.auto_renew ? "autoRenew" : "expiresAt", {
                  until: format.dateTime(new Date(data.expires_at), { dateStyle: "medium", timeStyle: "short" }),
                })}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => test.mutate()} disabled={test.isPending}>
                {t("test")}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="text-destructive"
                disabled={disconnect.isPending}
                onClick={() => void signOut()}
              >
                {oauth ? t("logout") : t("disconnect")}
              </Button>
            </div>
          </div>
        ) : (
          <p className="text-sm" role="status">
            {t("notConnected")}
          </p>
        )}

        <GitHubLogin data={data} onChange={refresh} />

        <form onSubmit={submit} className="flex flex-col gap-3">
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1.5 text-sm font-medium">{t("repos")}</legend>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={allRepos} onChange={(e) => setAll(e.target.checked)} />
              {t("allRepos")}
            </label>
            {!allRepos && (
              <textarea
                id={`${uid}-repos`}
                aria-label={t("repos")}
                rows={3}
                value={reposText}
                onChange={(e) => setRepos(e.target.value)}
                placeholder="owner/repository"
                className="bg-background px-3 py-2 font-mono text-sm pixel-frame pixel-sunken"
              />
            )}
            <p className="text-xs text-muted-foreground">{allRepos ? t("allReposHint") : t("reposHint")}</p>
          </fieldset>
          <p className="text-xs text-muted-foreground">{t("approvalsHint")}</p>
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground">{t("tokenAlternative")}</summary>
            <div className="mt-2 flex flex-col gap-1.5">
              <Label htmlFor={`${uid}-token`}>{data?.connected ? t("newToken") : t("token")}</Label>
              <Input
                id={`${uid}-token`}
                type="password"
                autoComplete="new-password"
                data-1p-ignore
                data-lpignore="true"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="github_pat_…"
              />
              <p className="text-xs text-muted-foreground">{t("tokenHint")}</p>
            </div>
          </details>
          <div>
            <Button type="submit" disabled={save.isPending || toSave === null || (!token && !data?.connected)}>
              {t("save")}
            </Button>
          </div>
        </form>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {toMessage(error).message}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
