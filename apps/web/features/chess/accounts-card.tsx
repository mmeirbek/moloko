"use client";

import type { ChessAccountOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { RefreshCw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { chessKeys, setChessAccounts, syncChess } from "@/lib/api/chess";

const SITES = [
  { site: "lichess", label: "lichess.org" },
  { site: "chesscom", label: "chess.com" },
] as const;

/** The owner's usernames on lichess and chess.com (empty = not imported). */
export function ChessAccountsCard({ accounts }: { accounts: ChessAccountOut[] }) {
  const t = useTranslations("chess");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const byId = Object.fromEntries(accounts.map((a) => [a.site, a])) as Partial<Record<"lichess" | "chesscom", ChessAccountOut>>;
  const [names, setNames] = useState({
    lichess: byId.lichess?.username ?? "",
    chesscom: byId.chesscom?.username ?? "",
  });
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: chessKeys.all });
  const save = useMutation({ mutationFn: () => setChessAccounts(names), onSuccess: invalidate });
  const sync = useMutation({ mutationFn: syncChess, onSuccess: invalidate });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };
  return (
    <Card id="chess-accounts">
      <CardHeader>
        <CardTitle>{t("accounts.title")}</CardTitle>
        <CardDescription>{t("accounts.description")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form className="flex flex-col gap-3" onSubmit={submit}>
          {SITES.map(({ site, label }) => {
            const account = byId[site];
            return (
              <div key={site} className="flex flex-col gap-1.5">
                <Label htmlFor={`chess-${site}`}>{label}</Label>
                <Input
                  id={`chess-${site}`}
                  value={names[site]}
                  maxLength={30}
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder={t("accounts.placeholder")}
                  onChange={(e) => setNames((n) => ({ ...n, [site]: e.target.value }))}
                />
                {account && (
                  <p className="text-xs text-muted-foreground">
                    {account.last_sync_at
                      ? t("accounts.synced", { when: format.relativeTime(new Date(account.last_sync_at)) })
                      : t("accounts.waiting")}
                    {account.last_error && <span className="block text-destructive">{account.last_error}</span>}
                  </p>
                )}
              </div>
            );
          })}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={save.isPending}>
              {t("accounts.save")}
            </Button>
            {accounts.length > 0 && (
              <Button type="button" variant="outline" disabled={sync.isPending} onClick={() => sync.mutate()}>
                <RefreshCw /> {t("accounts.syncNow")}
              </Button>
            )}
          </div>
          {sync.isSuccess && <p className="text-sm text-muted-foreground">{t("accounts.syncQueued")}</p>}
          {(save.error ?? sync.error) && (
            <p role="alert" className="text-sm text-destructive">
              {toMessage(save.error ?? sync.error).message}
            </p>
          )}
        </form>
      </CardContent>
    </Card>
  );
}
