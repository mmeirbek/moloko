"use client";

import { Chess } from "chess.js";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ArrowUpDown, RotateCcw, Send } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { streamAsk } from "@/lib/api/chess-coach";

import { replay, validFen } from "../chess-logic";
import { InteractiveBoard, type BoardMove } from "./interactive-board";
import { START_FEN } from "./lesson-engine";
import { TeacherBubble, TeacherLayout } from "./teacher-ui";
import { useCoachStream } from "./use-coach-stream";

interface Position {
  fen: string;
  sans: string[]; // moves made from `startFen` on the board, so the teacher sees how it came about
  startFen: string;
  lastMove: { from: string; to: string } | null;
}

const START: Position = { fen: START_FEN, sans: [], startFen: START_FEN, lastMove: null };

function pgnOf(position: Position): string | null {
  if (position.sans.length === 0) return null;
  const chess = new Chess(position.startFen);
  for (const san of position.sans) chess.move(san);
  return chess.pgn();
}

/** «Спросить»: set up a position (moves on the board, or paste a FEN / PGN) and ask the teacher. */
export function AskView() {
  const t = useTranslations("chess.teacher.ask");
  const [position, setPosition] = useState<Position>(START);
  const [orientation, setOrientation] = useState<"white" | "black">("white");
  const [paste, setPaste] = useState("");
  const [pasteError, setPasteError] = useState(false);
  const [question, setQuestion] = useState("");
  const { answer, run, clear } = useCoachStream();

  function load() {
    const text = paste.trim();
    const fen = validFen(text);
    if (fen) {
      setPosition({ fen, sans: [], startFen: fen, lastMove: null });
      setOrientation(fen.split(" ")[1] === "w" ? "white" : "black");
    } else {
      const game = replay(text);
      if (!game || game.plies.length === 0) {
        setPasteError(true);
        return;
      }
      const last = game.plies.at(-1)!;
      setPosition({ fen: last.fen, sans: game.plies.map((p) => p.san), startFen: game.startFen, lastMove: { from: last.from, to: last.to } });
    }
    setPasteError(false);
    clear();
  }

  function onMove(m: BoardMove) {
    setPosition((p) => ({ ...p, fen: m.fen, sans: [...p.sans, m.san], lastMove: { from: m.from, to: m.to } }));
    clear();
  }

  function ask() {
    const pgn = position.startFen === START_FEN ? pgnOf(position) : null;
    const body = pgn ? { pgn, question } : { fen: position.fen, question };
    void run(`ask-${position.fen}-${question}`, (h, signal) => streamAsk(body, h, signal));
  }

  const arrows = answer.facts?.fen === position.fen ? (answer.facts.arrows ?? []) : [];
  const lines = answer.facts?.fen === position.fen ? (answer.facts.lines ?? []) : [];

  return (
    <TeacherLayout
      board={
        <>
          <InteractiveBoard fen={position.fen} orientation={orientation} movable="turn" onMove={onMove} arrows={arrows} lastMove={position.lastMove} testId="ask-board" />
          <div className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="ghost" onClick={() => setOrientation((o) => (o === "white" ? "black" : "white"))}>
              <ArrowUpDown /> {t("flip")}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setPosition(START);
                clear();
              }}
            >
              <RotateCcw /> {t("reset")}
            </Button>
          </div>
        </>
      }
      panel={
        <>
          <p className="text-sm text-muted-foreground">{t("intro")}</p>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">{t("pasteLabel")}</span>
            <textarea
              value={paste}
              onChange={(e) => setPaste(e.target.value)}
              rows={3}
              placeholder={t("pastePlaceholder")}
              className="rounded-lg bg-surface p-2 font-mono text-xs pixel-frame"
              data-testid="ask-paste"
            />
          </label>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" onClick={load} disabled={!paste.trim()}>
              {t("load")}
            </Button>
            {pasteError && <span className="text-sm text-red-600 dark:text-red-400">{t("pasteError")}</span>}
          </div>
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              ask();
            }}
          >
            <Input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t("questionPlaceholder")}
              maxLength={500}
              aria-label={t("questionLabel")}
            />
            <Button type="submit" disabled={answer.streaming} data-testid="ask-button">
              <Send /> {t("ask")}
            </Button>
          </form>
          {(answer.streaming || answer.sentences.length > 0 || answer.error != null) && (
            <TeacherBubble sentences={answer.sentences} streaming={answer.streaming} done={answer.done} error={answer.error}>
              {lines.length > 0 && (
                <ol className="flex flex-col gap-1 border-t pt-2 text-sm" data-testid="engine-lines">
                  {/* The engine's Win% is for the side to move. */}
                  <li className="text-xs text-muted-foreground">{t(position.fen.split(" ")[1] === "b" ? "chancesBlack" : "chancesWhite")}</li>
                  {lines.map((l, i) => (
                    <li key={l.uci} className="flex gap-2">
                      <span className={i === 0 ? "shrink-0 whitespace-nowrap font-semibold text-emerald-700 dark:text-emerald-400" : "shrink-0 whitespace-nowrap text-sky-700 dark:text-sky-400"}>{Math.round(l.win)} %</span>
                      <span className="font-mono">{l.line}</span>
                    </li>
                  ))}
                </ol>
              )}
            </TeacherBubble>
          )}
        </>
      }
    />
  );
}
