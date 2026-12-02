"use client";

import type { ChessGameOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { chessKeys, getChess, listChessGames, type ChessGameFilter } from "@/lib/api/chess";
import { cn } from "@/lib/utils";

import { ChessAccountsCard } from "./accounts-card";

const SPEEDS = ["bullet", "blitz", "rapid", "classical", "correspondence"] as const;
const RESULTS = ["win", "loss", "draw"] as const;
const isSpeed = (s: string): s is (typeof SPEEDS)[number] | "ultraBullet" => s === "ultraBullet" || (SPEEDS as readonly string[]).includes(s);
const RESULT_DOT: Record<string, string> = {
  win: "bg-emerald-500",
  loss: "bg-red-500",
  draw: "bg-zinc-400",
  unknown: "bg-zinc-300",
};

function GameRow({ game }: { game: ChessGameOut }) {
  const t = useTranslations("chess");
  const format = useFormatter();
  const them = game.my_color === "white" ? game.black : game.white;
  const theirRating = game.my_color === "white" ? game.black_rating : game.white_rating;
  return (
    <li>
      <Link
        href={`/chess/games/${game.id}`}
        className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-accent"
        data-testid="chess-game-row"
      >
        <span className={cn("size-2.5 shrink-0 rounded-full", RESULT_DOT[game.my_result])} aria-label={t(`result.${game.my_result}`)} />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-medium">
            {t("vs", { name: them })}
            {theirRating ? <span className="text-muted-foreground"> ({theirRating})</span> : null}
          </span>
          <span className="truncate text-xs text-muted-foreground">
            {[
              format.dateTime(new Date(game.played_at), { dateStyle: "medium" }),
              isSpeed(game.speed) ? t(`speed.${game.speed}`) : game.speed,
              t(`color.${game.my_color}`),
              game.opening,
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
        </span>
        <span className="flex shrink-0 flex-col items-end text-xs">
          {game.analysis_status === "done" ? (
            <>
              <span className="font-medium">{game.accuracy != null ? `${Math.round(game.accuracy)} %` : "—"}</span>
              <span className="text-muted-foreground">{t("blundersShort", { count: game.blunders })}</span>
            </>
          ) : (
            <span className="text-muted-foreground">{t(`status.${game.analysis_status}`)}</span>
          )}
        </span>
      </Link>
    </li>
  );
}

function Select<T extends string>({
  label,
  value,
  options,
  onChange,
  render,
}: {
  label: string;
  value: T | undefined;
  options: readonly T[];
  onChange: (value: T | undefined) => void;
  render: (value: T) => string;
}) {
  const t = useTranslations("chess");
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <select
        className="h-9 rounded-lg bg-card px-2 text-sm pixel-frame"
        value={value ?? ""}
        onChange={(e) => onChange((e.target.value || undefined) as T | undefined)}
      >
        <option value="">{t("all")}</option>
        {options.map((o) => (
          <option key={o} value={o}>
            {render(o)}
          </option>
        ))}
      </select>
    </label>
  );
}

function GameList() {
  const t = useTranslations("chess");
  const [filter, setFilter] = useState<ChessGameFilter>({});
  const games = useQuery({ queryKey: chessKeys.games(filter), queryFn: ({ signal }) => listChessGames(filter, signal) });
  return (
    <section className="flex flex-col gap-3" aria-labelledby="chess-games">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="chess-games" className="text-lg font-semibold">
          {t("games")}
        </h2>
        <div className="flex flex-wrap gap-3">
          <Select label={t("speedLabel")} value={filter.speed as (typeof SPEEDS)[number] | undefined} options={SPEEDS} onChange={(speed) => setFilter((f) => ({ ...f, speed }))} render={(s) => t(`speed.${s}`)} />
          <Select label={t("resultLabel")} value={filter.result} options={RESULTS} onChange={(result) => setFilter((f) => ({ ...f, result }))} render={(r) => t(`result.${r}`)} />
        </div>
      </div>
      {games.isPending ? (
        <LoadingState />
      ) : games.error ? (
        <ErrorState error={games.error} onRetry={() => void games.refetch()} />
      ) : games.data.length === 0 ? (
        <p className="rounded-xl border p-4 text-sm text-muted-foreground">{t("noGames")}</p>
      ) : (
        <ul className="divide-y overflow-hidden rounded-xl bg-card pixel-frame">
          {games.data.map((g) => (
            <GameRow key={g.id} game={g} />
          ))}
        </ul>
      )}
    </section>
  );
}

/** /chess: usernames, the analysis queue, the games. */
export function ChessView() {
  const t = useTranslations("chess");
  const overview = useQuery({ queryKey: chessKeys.overview, queryFn: ({ signal }) => getChess(signal) });
  if (overview.isPending) return <LoadingState />;
  if (overview.error) return <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />;
  const { available, accounts, statuses } = overview.data;
  const waiting = (statuses.queued ?? 0) + (statuses.running ?? 0);
  return (
    <div className="flex flex-col gap-6">
      {!available && (
        <Card>
          <CardHeader>
            <CardTitle>{t("off.title")}</CardTitle>
            <CardDescription>{t("off.description")}</CardDescription>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto rounded-lg bg-muted p-3 text-xs">{"COMPOSE_PROFILES=chess\nCHESS_URL=http://chess:8097"}</pre>
          </CardContent>
        </Card>
      )}
      <ChessAccountsCard key={accounts.map((a) => a.username).join("|")} accounts={accounts} />
      {waiting > 0 && (
        <p className="text-sm text-muted-foreground" data-testid="chess-queue">
          {t("queue", { count: waiting })}
        </p>
      )}
      <GameList />
    </div>
  );
}
