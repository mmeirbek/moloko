"use client";

import type { CoachGameOut, CoachMoveOut, CoachOverviewOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";

import { ArrowUpDown, Flag, Lightbulb, Play, Undo2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import {
  coachHint,
  coachKeys,
  coachResign,
  coachTakeback,
  getCoach,
  playCoachMove,
  startCoachGame,
  streamAsk,
  streamMoveComment,
} from "@/lib/api/chess-coach";
import { cn } from "@/lib/utils";

import { moveNumber } from "../chess-logic";
import { InteractiveBoard, type BoardArrow, type BoardMove } from "./interactive-board";
import { ChancesBar, TeacherBubble, TeacherLayout, VERDICT_MARK, VerdictBadge, type Verdict } from "./teacher-ui";
import { useCoachStream } from "./use-coach-stream";

const BAD = new Set(["inaccuracy", "mistake", "blunder"]);
const turnOf = (fen: string) => (fen.split(" ")[1] === "w" ? "white" : "black");

function NewGame({ overview, onStarted }: { overview: CoachOverviewOut; onStarted: (game: CoachGameOut) => void }) {
  const t = useTranslations("chess.teacher.play");
  const toMessage = useErrorMessage();
  const [level, setLevel] = useState(overview.prefs.level);
  const [color, setColor] = useState<"white" | "black" | "random">("white");
  const start = useMutation({
    mutationFn: () =>
      startCoachGame(level, color === "random" ? (Math.random() < 0.5 ? "white" : "black") : color),
    onSuccess: onStarted,
  });
  return (
    <section className="flex flex-col gap-4 rounded-2xl bg-surface p-4 pixel-frame" data-testid="new-game">
      <div>
        <h2 className="text-lg font-semibold">{t("newTitle")}</h2>
        <p className="text-sm text-muted-foreground">{t("newDescription")}</p>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("level")}</legend>
        <div className="grid grid-cols-4 gap-1.5 sm:grid-cols-8">
          {overview.levels.map((l) => (
            <button
              key={l.level}
              type="button"
              aria-pressed={level === l.level}
              onClick={() => setLevel(l.level)}
              className={cn(
                "flex flex-col items-center rounded-lg px-1 py-2 text-sm hover:bg-accent",
                level === l.level ? "bg-primary text-primary-foreground hover:bg-primary" : "bg-muted",
              )}
            >
              <span className="font-semibold">{l.level}</span>
              <span className="text-[11px] opacity-80">{l.kind === "human" ? `≈${l.elo}` : t("engine")}</span>
            </button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground" data-testid="level-kind">
          {overview.levels.find((l) => l.level === level)?.kind === "engine" ? t("engineHint") : t("humanHint")}
        </p>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("color")}</legend>
        <div className="flex gap-1.5">
          {(["white", "black", "random"] as const).map((c) => (
            <Button key={c} type="button" size="sm" variant={color === c ? "default" : "outline"} aria-pressed={color === c} onClick={() => setColor(c)}>
              {t(`colors.${c}`)}
            </Button>
          ))}
        </div>
      </fieldset>
      {!overview.model && <p className="text-xs text-muted-foreground">{t("noModel")}</p>}
      {start.error && <p className="text-sm text-red-600 dark:text-red-400">{toMessage(start.error).message}</p>}
      <Button onClick={() => start.mutate()} disabled={start.isPending} data-testid="start-game" className="self-start">
        <Play /> {start.isPending ? t("starting") : t("start")}
      </Button>
    </section>
  );
}

function MoveList({ moves, selected, onPick }: { moves: CoachMoveOut[]; selected: number | null; onPick: (ply: number) => void }) {
  const t = useTranslations("chess.teacher.verdict");
  const list = useRef<HTMLOListElement>(null);
  // Keep the newest move in view inside the list only, never scroll the page.
  useEffect(() => {
    const el = list.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [moves.length]);
  if (moves.length === 0) return null;
  return (
    <ol ref={list} className="flex max-h-28 flex-wrap content-start gap-x-1 gap-y-0.5 overflow-y-auto font-mono text-sm" data-testid="teacher-moves">
      {moves.map((m) => (
        <li key={m.ply}>
          <button
            type="button"
            disabled={m.by !== "me"}
            onClick={() => onPick(m.ply)}
            aria-current={selected === m.ply ? "step" : undefined}
            className={cn("rounded px-1 py-0.5 enabled:hover:bg-accent", selected === m.ply && "bg-accent font-semibold")}
          >
            {m.ply % 2 === 1 && <span className="text-muted-foreground">{moveNumber(m.ply)}</span>}
            {m.san}
            {m.verdict && (
              <sup className={cn("ml-0.5", BAD.has(m.verdict) ? "text-red-600 dark:text-red-400" : "text-emerald-600 dark:text-emerald-400")} title={t(m.verdict)}>
                {VERDICT_MARK[m.verdict as Verdict]}
              </sup>
            )}
          </button>
        </li>
      ))}
    </ol>
  );
}

function Game({ initial, onNew }: { initial: CoachGameOut; onNew: () => void }) {
  const t = useTranslations("chess.teacher.play");
  const tVerdict = useTranslations("chess.teacher.verdict");
  const toMessage = useErrorMessage();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const [game, setGame] = useState(initial);
  const [pendingFen, setPendingFen] = useState<string | null>(null);
  const [flipped, setFlipped] = useState(false);
  // Looking at one of my moves: the board after it (threat) or before it (the better move).
  const [review, setReview] = useState<{ ply: number; view: "after" | "best" } | null>(null);
  const [hint, setHint] = useState<{ stage: 1 | 2; from: string; to: string; san: string; line: string; fen: string } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const { answer, run, clear } = useCoachStream();

  const mine = game.moves.filter((m) => m.by === "me");
  const shownPly = review?.ply ?? mine.at(-1)?.ply ?? null;
  const shownIndex = game.moves.findIndex((m) => m.ply === shownPly && m.by === "me");
  const shown = game.moves[shownIndex] ?? null;
  const fenBefore = shownIndex > 0 ? (game.moves[shownIndex - 1]?.fen_after ?? game.start_fen) : game.start_fen;
  const myTurn = game.status === "active" && turnOf(game.fen) === game.my_color && !pendingFen && !review;
  const activeHint = hint && hint.fen === game.fen ? hint : null;

  function update(next: CoachGameOut) {
    setGame(next);
    setPendingFen(null);
    void queryClient.invalidateQueries({ queryKey: coachKeys.overview });
  }

  function comment(ply: number, why: boolean) {
    void run(`move-${game.id}-${ply}-${why}`, (h, signal) => streamMoveComment(game.id, ply, why, h, signal));
  }

  const move = useMutation({
    mutationFn: (m: BoardMove) => playCoachMove(game.id, m.uci, plyOf(game.fen)),
    onSuccess: (next) => {
      update(next);
      setReview(null);
      const last = next.moves.filter((m) => m.by === "me").at(-1);
      clear();
      if (last?.verdict && BAD.has(last.verdict)) {
        setReview({ ply: last.ply, view: "after" });
        comment(last.ply, false);
      }
    },
    onError: (e) => {
      setPendingFen(null);
      setError(e);
    },
  });
  const hintMutation = useMutation({
    mutationFn: () => coachHint(game.id),
    onSuccess: (h) => {
      setGame(h.game);
      setHint({ stage: 1, from: h.from_square, to: h.to_square, san: h.san, line: h.line, fen: h.game.fen });
    },
    onError: setError,
  });
  const takeback = useMutation({
    mutationFn: () => coachTakeback(game.id),
    onSuccess: (g) => {
      update(g);
      clear();
      setReview(null);
    },
    onError: setError,
  });
  const resign = useMutation({ mutationFn: () => coachResign(game.id), onSuccess: update, onError: setError });

  function onBoardMove(m: BoardMove) {
    setError(null);
    setPendingFen(m.fen);
    move.mutate(m);
  }

  const last = game.moves.at(-1);
  const reviewing = review && shown ? review : null;
  const bad = BAD.has(shown?.verdict ?? "");
  const boardFen = reviewing ? (reviewing.view === "best" ? fenBefore : shown!.fen_after) : (pendingFen ?? game.fen);
  const lastMove = reviewing
    ? reviewing.view === "after"
      ? { from: shown!.uci.slice(0, 2), to: shown!.uci.slice(2, 4) }
      : null
    : last && !pendingFen
      ? { from: last.uci.slice(0, 2), to: last.uci.slice(2, 4) }
      : null;
  const arrows: BoardArrow[] = useMemo(() => {
    if (reviewing && shown) {
      const keep = reviewing.view === "best" ? ["good", "idea"] : bad ? ["bad", "threat"] : ["idea"];
      return (shown.arrows ?? [])
        .filter((a) => keep.includes(a.kind))
        .map((a) => ({ from: a.from_square, to: a.to_square, kind: a.kind }));
    }
    if (pendingFen) return [];
    if (answer.key.startsWith("plan") && answer.facts?.arrows) return answer.facts.arrows;
    if (activeHint?.stage === 2) return [{ from: activeHint.from, to: activeHint.to, kind: "good" }];
    return [];
  }, [reviewing, shown, bad, pendingFen, answer, activeHint]);
  const marks = !reviewing && activeHint?.stage === 1 ? [activeHint.from] : [];

  const streamingThis = answer.key.startsWith(`move-${game.id}-${shown?.ply}-`);
  const over = game.status !== "active";

  return (
    <TeacherLayout
      board={
        <>
          <InteractiveBoard
            fen={boardFen}
            orientation={flipped ? (game.my_color === "white" ? "black" : "white") : game.my_color}
            movable={myTurn ? "turn" : "none"}
            onMove={onBoardMove}
            arrows={arrows}
            marks={marks}
            lastMove={lastMove}
          />
          <ChancesBar win={game.my_win} />
          {/* Phones: the comment is below the fold; a one-line verdict right under the board opens it. */}
          {shown?.verdict && BAD.has(shown.verdict) && (
            <button
              type="button"
              className={cn(
                "flex min-h-11 items-center gap-2 self-start rounded-lg bg-muted px-3 text-sm md:hidden",
                "text-red-700 dark:text-red-300",
              )}
              onClick={() => {
                document.getElementById("teacher-comment")?.scrollIntoView({ behavior: "smooth", block: "start" });
                if (shown.comment_kind === "template" && !streamingThis) comment(shown.ply, true);
              }}
              data-testid="verdict-chip"
            >
              <span className="font-mono font-semibold" aria-hidden>
                {VERDICT_MARK[shown.verdict as Verdict]}
              </span>
              {tVerdict(shown.verdict as Verdict)} · <span className="underline underline-offset-2">{t("why")}</span>
            </button>
          )}
          <MoveList
            moves={game.moves}
            selected={reviewing ? shownPly : null}
            onPick={(ply) => {
              setReview({ ply, view: "after" });
              clear();
            }}
          />
        </>
      }
      panel={
        <>
          <p className="text-sm text-muted-foreground" role="status" data-testid="game-status">
            {over
              ? t(`over.${game.status as "finished" | "resigned"}`, { result: game.result ?? "" })
              : pendingFen || move.isPending
                ? t("thinking")
                : review
                  ? t("reviewing")
                  : myTurn
                    ? t("yourMove")
                    : t("waiting")}
          </p>
          {error != null && <p className="text-sm text-red-600 dark:text-red-400">{toMessage(error).message}</p>}
          {answer.key.startsWith("plan") ? (
            <TeacherBubble
              title={t("planTitle")}
              sentences={answer.sentences}
              streaming={answer.streaming}
              done={answer.done}
              error={answer.error}
            />
          ) : shown ? (
            <TeacherBubble
              id="teacher-comment"
              title={
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-mono">{moveNumber(shown.ply)} {shown.san}</span>
                  {shown.verdict && <VerdictBadge verdict={shown.verdict as Verdict} />}
                </span>
              }
              sentences={streamingThis ? answer.sentences : shown.comment ? [shown.comment] : []}
              streaming={streamingThis && answer.streaming}
              done={streamingThis ? answer.done : shown.comment_kind ? { kind: shown.comment_kind, removed: 0, model: null } : null}
              error={streamingThis ? answer.error : null}
            >
              {reviewing && (
                <p className="text-xs text-muted-foreground" data-testid="review-note">
                  {reviewing.view === "best" ? t("boardBefore") : bad ? t("boardAfterBad") : t("boardAfter")}
                </p>
              )}
              <div className="flex flex-wrap gap-1.5">
                {reviewing && bad && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setReview({ ...reviewing, view: reviewing.view === "best" ? "after" : "best" })}
                    data-testid="toggle-best"
                  >
                    {reviewing.view === "best" ? t("showThreat") : t("showBest", { san: shown.best_san ?? "" })}
                  </Button>
                )}
                {!reviewing && (
                  <Button size="sm" variant="ghost" onClick={() => setReview({ ply: shown.ply, view: "after" })}>
                    {t("review")}
                  </Button>
                )}
                {shown.comment_kind === "template" && !(streamingThis && answer.streaming) && (
                  <Button size="sm" variant="outline" onClick={() => comment(shown.ply, true)} data-testid="why">
                    {t("why")}
                  </Button>
                )}
                {BAD.has(shown.verdict ?? "") && shown.ply === mine.at(-1)?.ply && !over && (
                  <Button size="sm" variant="outline" onClick={() => takeback.mutate()} disabled={takeback.isPending}>
                    <Undo2 /> {t("retry")}
                  </Button>
                )}
                {reviewing && (
                  <Button size="sm" onClick={() => setReview(null)} data-testid="continue">
                    {t("continue")}
                  </Button>
                )}
              </div>
            </TeacherBubble>
          ) : (
            <TeacherBubble sentences={[t(game.my_color === "white" ? "helloWhite" : "helloBlack")]} />
          )}
          {activeHint && (
            <p className="rounded-lg bg-muted p-2 text-sm" data-testid="hint">
              {activeHint.stage === 1 ? t("hint1", { square: activeHint.from }) : t("hint2", { san: activeHint.san, line: activeHint.line })}
            </p>
          )}
          <div className="flex flex-wrap gap-1.5">
            {!over && (
              <Button
                size="sm"
                variant="outline"
                disabled={!myTurn || hintMutation.isPending}
                onClick={() => (activeHint?.stage === 1 ? setHint({ ...activeHint, stage: 2 }) : hintMutation.mutate())}
                data-testid="hint-button"
                title={myTurn ? undefined : t("onYourTurn")}
              >
                <Lightbulb /> {activeHint?.stage === 1 ? t("showMove") : t("hint")}
              </Button>
            )}
            {!over && (
              <Button
                size="sm"
                variant="outline"
                disabled={!myTurn}
                title={myTurn ? undefined : t("onYourTurn")}
                onClick={() => void run(`plan-${game.fen}`, (h, s) => streamAsk({ fen: game.fen, question: t("planQuestion") }, h, s))}
              >
                {t("plan")}
              </Button>
            )}
            <Button size="sm" variant="outline" disabled={mine.length === 0 || takeback.isPending || game.status === "resigned"} onClick={() => takeback.mutate()}>
              <Undo2 /> {t("takeback")}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setFlipped((f) => !f)} title={t("flip")}>
              <ArrowUpDown /> {t("flipShort")}
            </Button>
            {!over ? (
              <Button
                size="sm"
                variant="ghost"
                onClick={async () => {
                  if (await confirm({ title: t("resignConfirm"), destructive: true, confirmLabel: t("resign") })) resign.mutate();
                }}
              >
                <Flag /> {t("resign")}
              </Button>
            ) : (
              <Button size="sm" onClick={onNew} data-testid="new-game-button">
                <Play /> {t("again")}
              </Button>
            )}
          </div>
          {!over && !myTurn && <p className="text-xs text-muted-foreground">{t("onYourTurn")}</p>}
        </>
      }
    />
  );
}

function plyOf(fen: string): number {
  const [, turn, , , , full] = fen.split(" ");
  return (Number(full || 1) - 1) * 2 + (turn === "w" ? 1 : 2);
}

/** «Играть»: a game against the teacher, who comments on every move from the engine's lines. */
export function PlayView() {
  const overview = useQuery({ queryKey: coachKeys.overview, queryFn: ({ signal }) => getCoach(signal) });
  const [started, setStarted] = useState<CoachGameOut | null>(null);
  const [fresh, setFresh] = useState(false);
  if (overview.isPending) return <LoadingState />;
  if (overview.error) return <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />;
  const game = fresh ? started : (started ?? overview.data.game);
  if (!game) {
    return (
      <NewGame
        overview={overview.data}
        onStarted={(g) => {
          setStarted(g);
          setFresh(true);
        }}
      />
    );
  }
  return (
    <Game
      key={game.id}
      initial={game}
      onNew={() => {
        setStarted(null);
        setFresh(true);
      }}
    />
  );
}
