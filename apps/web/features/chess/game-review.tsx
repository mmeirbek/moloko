"use client";

import type { ChessGameDetail, ChessMistakeOut, ChessPlyEval } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useMemo, useState } from "react";

import { ArrowLeft, ChevronLeft, ChevronRight, ExternalLink, RefreshCw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { chessKeys, getChessGame, reanalyseChessGame } from "@/lib/api/chess";
import { cn } from "@/lib/utils";

import { ChessBoardView } from "./board";
import { fenAt, moveNumber, replay, squaresOf, type Replay } from "./chess-logic";
import { openingName } from "./openings";

const TAGS = ["hung_piece", "missed_mate", "missed_win_material", "allowed_tactic", "time_trouble"] as const;
const isTag = (tag: string): tag is (typeof TAGS)[number] => (TAGS as readonly string[]).includes(tag);
const MARK: Record<ChessMistakeOut["severity"], string> = { blunder: "??", mistake: "?", inaccuracy: "?!" };
const TONE: Record<ChessMistakeOut["severity"], string> = {
  blunder: "text-red-600 dark:text-red-400",
  mistake: "text-orange-600 dark:text-orange-400",
  inaccuracy: "text-yellow-600 dark:text-yellow-400",
};

/** White's chances move by move as a filled line; tap to jump to a move. No animation. */
function EvalGraph({ evals, ply, onPick }: { evals: ChessPlyEval[]; ply: number; onPick: (ply: number) => void }) {
  const t = useTranslations("chess");
  if (evals.length < 2) return null;
  const w = 300;
  const h = 48;
  const x = (i: number) => (i / evals.length) * w;
  const y = (win: number) => h - (win / 100) * h;
  const points = [`0,${y(50)}`, ...evals.map((e, i) => `${x(i + 1)},${y(e.win)}`)];
  const area = `M0,${h} L${points.join(" L")} L${w},${h} Z`;
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="none"
      className="h-12 w-full max-w-[480px] cursor-pointer rounded-md bg-zinc-800"
      role="img"
      aria-label={t("graph")}
      onClick={(e) => {
        const box = e.currentTarget.getBoundingClientRect();
        onPick(Math.round(((e.clientX - box.left) / box.width) * evals.length));
      }}
    >
      <path d={area} className="fill-zinc-100" />
      <line x1={0} x2={w} y1={h / 2} y2={h / 2} className="stroke-zinc-500" strokeWidth={0.5} />
      <line x1={x(ply)} x2={x(ply)} y1={0} y2={h} className="stroke-sky-500" strokeWidth={1.5} />
    </svg>
  );
}

function MoveList({
  game,
  mistakes,
  ply,
  onPick,
}: {
  game: Replay;
  mistakes: Map<number, ChessMistakeOut>;
  ply: number;
  onPick: (ply: number) => void;
}) {
  return (
    <ol className="flex flex-wrap gap-x-1 gap-y-0.5 font-mono text-sm" data-testid="chess-moves">
      {game.plies.map((p) => {
        const m = mistakes.get(p.ply);
        return (
          <li key={p.ply}>
            <button
              type="button"
              onClick={() => onPick(p.ply)}
              aria-current={p.ply === ply ? "step" : undefined}
              className={cn("rounded px-1 py-0.5 hover:bg-accent", p.ply === ply && "bg-accent font-semibold", m && TONE[m.severity])}
            >
              {p.ply % 2 === 1 && <span className="text-muted-foreground">{moveNumber(p.ply)}</span>}
              {p.san}
              {m && MARK[m.severity]}
            </button>
          </li>
        );
      })}
    </ol>
  );
}

/** One key moment: first the position (think yourself), then the engine's answer. */
function Moment({ mistake, active, onShow }: { mistake: ChessMistakeOut; active: boolean; onShow: (reveal: boolean) => void }) {
  const t = useTranslations("chess");
  const [revealed, setRevealed] = useState(false);
  const best = mistake.lines[0];
  return (
    <li className={cn("flex flex-col gap-2 rounded-xl bg-surface p-3 pixel-frame", active && "ring-2 ring-sky-500")} data-testid="chess-moment">
      <p className="text-sm">
        <span className={cn("font-mono font-semibold", TONE[mistake.severity])}>
          {moveNumber(mistake.ply)} {mistake.played_san}
          {MARK[mistake.severity]}
        </span>{" "}
        · {t(`severity.${mistake.severity}`)} · {t(`phase.${mistake.phase}`)} ·{" "}
        {t("chances", { before: Math.round(mistake.win_before), after: Math.round(mistake.win_after) })}
      </p>
      {mistake.tags.length > 0 && (
        <p className="text-xs text-muted-foreground">{mistake.tags.map((tag) => (isTag(tag) ? t(`tags.${tag}`) : tag)).join(" · ")}</p>
      )}
      {revealed && best ? (
        <p className="text-sm">
          {t("better")} <span className="font-mono font-semibold">{best.pv_san.slice(0, 6).join(" ")}</span>
          {mistake.lines.length > 1 && (
            <span className="block text-xs text-muted-foreground">
              {t("alsoGood")} {mistake.lines.slice(1).map((l) => l.san).join(", ")}
            </span>
          )}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            setRevealed(false);
            onShow(false);
          }}
        >
          {t("thinkFirst")}
        </Button>
        {best && (
          <Button
            size="sm"
            onClick={() => {
              setRevealed(true);
              onShow(true);
            }}
          >
            {t("showAnswer")}
          </Button>
        )}
      </div>
    </li>
  );
}

function Header({ game }: { game: ChessGameDetail }) {
  const t = useTranslations("chess");
  const locale = useLocale();
  const format = useFormatter();
  return (
    <div className="flex flex-col gap-1">
      <Link href="/chess" className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" /> {t("back")}
      </Link>
      <h1 className="text-xl font-semibold tracking-tight">
        {game.white} {game.white_rating ? `(${game.white_rating})` : ""} – {game.black} {game.black_rating ? `(${game.black_rating})` : ""}
      </h1>
      <p className="text-sm text-muted-foreground">
        {[
          game.result,
          t(`result.${game.my_result}`),
          format.dateTime(new Date(game.played_at), { dateStyle: "medium", timeStyle: "short" }),
          game.time_control,
          [game.eco, openingName(game.opening, locale)].filter(Boolean).join(" "),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </div>
  );
}

function Review({ game }: { game: ChessGameDetail }) {
  const t = useTranslations("chess");
  if (!game.review) return null;
  return (
    <section className="flex flex-col gap-2" aria-labelledby="chess-review">
      <h2 id="chess-review" className="text-lg font-semibold">
        {t("review")}
      </h2>
      <div className="flex flex-col gap-2 text-sm whitespace-pre-wrap">{game.review}</div>
      {game.review_kind && (
        <p className="text-xs text-muted-foreground">
          {t(`reviewKind.${game.review_kind}`, { model: game.review_model ?? "" })}
        </p>
      )}
    </section>
  );
}

function GameBody({ game }: { game: ChessGameDetail }) {
  const t = useTranslations("chess");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const moves = useMemo(() => replay(game.pgn), [game.pgn]);
  const mistakes = useMemo(() => new Map(game.mistakes_list.map((m) => [m.ply, m])), [game.mistakes_list]);
  const [ply, setPly] = useState(0);
  const [answer, setAnswer] = useState<ChessMistakeOut | null>(null);
  const again = useMutation({
    mutationFn: () => reanalyseChessGame(game.id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: chessKeys.all }),
  });
  if (!moves) return <p role="alert">{t("unreadable")}</p>;
  const total = moves.plies.length;
  const go = (next: number) => {
    setAnswer(null);
    setPly(Math.max(0, Math.min(total, next)));
  };
  const fen = fenAt(moves, ply);
  const last = ply > 0 ? moves.plies[ply - 1] : null;
  const bestArrow = answer && answer.ply - 1 === ply ? squaresOf(fen, answer.best_san) : null;
  const pending = game.analysis_status === "queued" || game.analysis_status === "running";
  return (
    <div className="flex flex-col gap-5 md:flex-row md:items-start">
      <div className="flex w-full flex-col gap-2 md:w-[480px] md:shrink-0">
        <ChessBoardView
          fen={fen}
          orientation={game.my_color}
          highlight={bestArrow ? null : last}
          arrows={bestArrow ? [{ startSquare: bestArrow.from, endSquare: bestArrow.to, color: "rgb(34, 197, 94)" }] : []}
        />
        <EvalGraph evals={game.evals} ply={ply} onPick={go} />
        <div className="flex items-center justify-between gap-2">
          <Button size="icon" variant="outline" aria-label={t("first")} onClick={() => go(0)} disabled={ply === 0}>
            <ChevronLeft />
            <ChevronLeft className="-ml-3" />
          </Button>
          <Button size="icon" variant="outline" aria-label={t("previous")} onClick={() => go(ply - 1)} disabled={ply === 0}>
            <ChevronLeft />
          </Button>
          <span className="min-w-24 text-center font-mono text-sm">{last ? `${moveNumber(last.ply)} ${last.san}` : t("start")}</span>
          <Button size="icon" variant="outline" aria-label={t("next")} onClick={() => go(ply + 1)} disabled={ply === total}>
            <ChevronRight />
          </Button>
          <Button size="icon" variant="outline" aria-label={t("last")} onClick={() => go(total)} disabled={ply === total}>
            <ChevronRight />
            <ChevronRight className="-ml-3" />
          </Button>
        </div>
        <MoveList game={moves} mistakes={mistakes} ply={ply} onPick={go} />
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-4">
        {pending && <p className="rounded-xl border p-3 text-sm">{t(`status.${game.analysis_status}`)}</p>}
        {game.analysis_status === "skipped" && <p className="rounded-xl border p-3 text-sm">{t("skippedHint")}</p>}
        {game.analysis_status === "failed" && (
          <p role="alert" className="rounded-xl border p-3 text-sm">
            {t("failed")} {game.analysis_error}
          </p>
        )}
        {game.analysis_status === "done" && (
          <p className="text-sm" data-testid="chess-summary">
            {t("summary", {
              accuracy: game.accuracy != null ? Math.round(game.accuracy) : "—",
              blunders: game.blunders,
              mistakes: game.mistakes,
              inaccuracies: game.inaccuracies,
            })}
          </p>
        )}
        {game.mistakes_list.length > 0 && (
          <section className="flex flex-col gap-2" aria-labelledby="chess-moments">
            <h2 id="chess-moments" className="text-lg font-semibold">
              {t("moments")}
            </h2>
            <ul className="flex flex-col gap-2">
              {game.mistakes_list.map((m) => (
                <Moment
                  key={m.ply}
                  mistake={m}
                  active={ply === m.ply - 1}
                  onShow={(reveal) => {
                    setPly(m.ply - 1);
                    setAnswer(reveal ? m : null);
                  }}
                />
              ))}
            </ul>
          </section>
        )}
        <Review game={game} />
        <div className="flex flex-wrap gap-2">
          {!pending && (
            <Button variant="outline" size="sm" disabled={again.isPending} onClick={() => again.mutate()}>
              <RefreshCw /> {t("reanalyse")}
            </Button>
          )}
          {game.url && (
            <Button variant="ghost" size="sm" asChild>
              <a href={game.url} target="_blank" rel="noopener noreferrer nofollow">
                <ExternalLink /> {t(`openOn.${game.site}`)}
              </a>
            </Button>
          )}
        </div>
        {again.error && (
          <p role="alert" className="text-sm text-destructive">
            {toMessage(again.error).message}
          </p>
        )}
      </div>
    </div>
  );
}

/** /chess/games/[id]: the board, the eval graph, the moves, the key moments and the review. */
export function GameReview({ gameId }: { gameId: string }) {
  const game = useQuery({ queryKey: chessKeys.game(gameId), queryFn: ({ signal }) => getChessGame(gameId, signal) });
  if (game.isPending) return <LoadingState />;
  if (game.error) return <ErrorState error={game.error} onRetry={() => void game.refetch()} />;
  return (
    <div className="flex flex-col gap-4">
      <Header game={game.data} />
      <GameBody game={game.data} />
    </div>
  );
}
