"use client";

import { useTranslations } from "next-intl";
import { useMemo, useState, type ReactNode } from "react";

import { ChevronLeft, ChevronRight } from "@/components/icons";
import { Button } from "@/components/ui/button";

import { ChessBoardView } from "./board";
import { type BoardBlock, boardBlock, fenAt, moveNumber } from "./chess-logic";

/** A ```fen / ```pgn code block of a chat answer: a board when chess.js accepts it, else `fallback`
 *  (the code). Loaded lazily by features/chat/markdown.tsx. While a game streams in, the board
 *  starts over at its last move whenever a move is added. */
export function ChessCodeBlock({ language, code, fallback }: { language: string; code: string; fallback: ReactNode }) {
  const block = useMemo(() => boardBlock(language, code), [language, code]);
  if (!block) return fallback;
  return <ChessBoardBlock key={block.kind === "pgn" ? block.game.plies.length : block.fen} block={block} />;
}

/** A ```fen or ```pgn block of a chat answer drawn as a board (a game can be stepped through). */
export function ChessBoardBlock({ block }: { block: BoardBlock }) {
  const t = useTranslations("chess");
  const total = block.kind === "pgn" ? block.game.plies.length : 0;
  const [ply, setPly] = useState(total);
  if (block.kind === "fen") {
    return (
      <figure className="my-3 flex flex-col gap-1" data-testid="chat-chess-board">
        <ChessBoardView fen={block.fen} orientation={block.fen.split(" ")[1] === "b" ? "black" : "white"} />
      </figure>
    );
  }
  const current = ply > 0 ? block.game.plies[ply - 1] : null;
  return (
    <figure className="my-3 flex flex-col gap-2" data-testid="chat-chess-board">
      <ChessBoardView fen={fenAt(block.game, ply)} highlight={current} />
      <figcaption className="flex items-center gap-2 text-sm">
        <Button size="icon" variant="outline" aria-label={t("previous")} disabled={ply <= 0} onClick={() => setPly(ply - 1)}>
          <ChevronLeft />
        </Button>
        <span className="min-w-20 text-center font-mono">{current ? `${moveNumber(current.ply)} ${current.san}` : t("start")}</span>
        <Button size="icon" variant="outline" aria-label={t("next")} disabled={ply >= total} onClick={() => setPly(ply + 1)}>
          <ChevronRight />
        </Button>
      </figcaption>
    </figure>
  );
}
