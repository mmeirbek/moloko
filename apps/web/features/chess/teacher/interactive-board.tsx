"use client";

import { Chess, type Square } from "chess.js";
import { useTranslations } from "next-intl";
import { useId, useMemo, useState, type CSSProperties } from "react";
import { Chessboard, type Arrow } from "react-chessboard";

import { cn } from "@/lib/utils";

/** What the teacher draws. good = the better move, bad = the played mistake, threat = what the
 *  opponent now threatens, idea = what a tactic hits or another engine line. */
export type ArrowKind = "good" | "bad" | "threat" | "idea";
export interface BoardArrow {
  from: string;
  to: string;
  kind: ArrowKind;
}

export interface BoardMove {
  from: string;
  to: string;
  promotion?: string;
  uci: string;
  san: string;
  fen: string; // after the move
}

// Readable on both the light and the dark theme (the board keeps its own colours).
const ARROW_COLOR: Record<ArrowKind, string> = {
  good: "rgb(22, 163, 74)",
  bad: "rgb(220, 38, 38)",
  threat: "rgb(234, 88, 12)",
  idea: "rgb(37, 99, 235)",
};
const PROMOTIONS = ["q", "r", "b", "n"] as const;
const GLYPH: Record<string, string> = { q: "♛", r: "♜", b: "♝", n: "♞" };

/**
 * A board the owner plays on (react-chessboard, MIT; rules by chess.js, BSD-2): drag or tap a
 * piece then a square, only legal moves, a promotion menu, the last move, check, the teacher's
 * arrows and highlighted squares. Full width up to 480 px (358 px on an iPhone 14).
 */
export function InteractiveBoard({
  fen,
  orientation = "white",
  movable = "none",
  onMove,
  arrows = [],
  marks = [],
  lastMove,
  testId = "teacher-board",
}: {
  fen: string;
  orientation?: "white" | "black";
  /** Whose pieces the owner may move: the side to move only ("turn"), or nobody. */
  movable?: "turn" | "none";
  onMove?: (move: BoardMove) => void;
  arrows?: BoardArrow[];
  marks?: string[];
  lastMove?: { from: string; to: string } | null;
  testId?: string;
}) {
  const t = useTranslations("chess.teacher.board");
  const id = useId();
  const [selected, setSelected] = useState<string | null>(null);
  const [promotion, setPromotion] = useState<{ from: string; to: string } | null>(null);
  const [shownFen, setShownFen] = useState(fen);
  if (shownFen !== fen) {
    // A new position from the parent: forget a half-made move (render-time reset, no effect).
    setShownFen(fen);
    setSelected(null);
    setPromotion(null);
  }

  const chess = useMemo(() => {
    try {
      return new Chess(fen);
    } catch {
      return null;
    }
  }, [fen]);
  const canMove = movable === "turn" && chess !== null && !chess.isGameOver() && Boolean(onMove);
  const targets = useMemo(() => {
    if (!chess || !selected) return [] as string[];
    return chess.moves({ square: selected as Square, verbose: true }).map((m) => m.to);
  }, [chess, selected]);

  function play(from: string, to: string, promo?: string): boolean {
    if (!chess || !canMove) return false;
    const legal = chess.moves({ square: from as Square, verbose: true }).filter((m) => m.to === to);
    if (legal.length === 0) return false;
    if (legal.some((m) => m.promotion) && !promo) {
      setPromotion({ from, to });
      setSelected(null);
      return false;
    }
    const next = new Chess(fen);
    const move = next.move({ from, to, promotion: promo });
    setSelected(null);
    setPromotion(null);
    onMove?.({ from, to, promotion: promo, uci: from + to + (promo ?? ""), san: move.san, fen: next.fen() });
    return true;
  }

  function ownPiece(square: string): boolean {
    const piece = chess?.get(square as Square);
    return Boolean(piece && chess && piece.color === chess.turn());
  }

  const squareStyles: Record<string, CSSProperties> = {};
  if (lastMove) {
    squareStyles[lastMove.from] = { backgroundColor: "rgba(250, 204, 21, 0.38)" };
    squareStyles[lastMove.to] = { backgroundColor: "rgba(250, 204, 21, 0.5)" };
  }
  for (const square of marks) squareStyles[square] = { boxShadow: "inset 0 0 0 4px rgba(37, 99, 235, 0.75)" };
  if (chess?.inCheck()) {
    const king = chess.findPiece({ type: "k", color: chess.turn() })[0];
    if (king) squareStyles[king] = { background: "radial-gradient(circle, rgba(239,68,68,0.85) 0%, rgba(239,68,68,0.25) 60%, transparent 75%)" };
  }
  if (selected) squareStyles[selected] = { ...squareStyles[selected], backgroundColor: "rgba(56, 189, 248, 0.45)" };
  for (const square of targets) {
    const capture = Boolean(chess?.get(square as Square));
    squareStyles[square] = {
      ...squareStyles[square],
      background: capture
        ? "radial-gradient(circle, transparent 58%, rgba(15, 23, 42, 0.35) 60%)"
        : "radial-gradient(circle, rgba(15, 23, 42, 0.32) 22%, transparent 24%)",
    };
  }

  const boardArrows: Arrow[] = arrows
    .filter((a) => a.from !== a.to)
    .map((a) => ({ startSquare: a.from, endSquare: a.to, color: ARROW_COLOR[a.kind] }));

  return (
    <div className="relative w-full max-w-[480px] touch-manipulation" data-testid={testId}>
      <div className="overflow-hidden rounded-md">
        <Chessboard
          options={{
            id: `teacher-${id}`,
            position: fen,
            boardOrientation: orientation,
            allowDragging: canMove,
            dragActivationDistance: 8, // a tap on a phone is a tap, not a tiny drag
            allowDrawingArrows: false,
            arrows: boardArrows,
            squareStyles,
            animationDurationInMs: 220,
            canDragPiece: ({ square }) => canMove && square !== null && ownPiece(square),
            onPieceDrop: ({ sourceSquare, targetSquare }) =>
              targetSquare ? play(sourceSquare, targetSquare) : false,
            onSquareClick: ({ square }) => {
              if (!canMove) return;
              if (selected && targets.includes(square)) play(selected, square);
              else if (ownPiece(square)) setSelected(square === selected ? null : square);
              else setSelected(null);
            },
          }}
        />
      </div>
      {promotion && (
        <div
          role="dialog"
          aria-label={t("promote")}
          className="absolute inset-0 flex items-center justify-center bg-black/40"
        >
          <div className="flex gap-1 rounded-xl bg-card p-2 shadow-lg pixel-frame">
            {PROMOTIONS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => play(promotion.from, promotion.to, p)}
                className={cn("flex size-14 items-center justify-center rounded-lg text-4xl hover:bg-accent focus-visible:bg-accent")}
                aria-label={t(`piece.${p}`)}
              >
                <span aria-hidden className={chess?.turn() === "w" ? "text-zinc-50 [text-shadow:0_0_2px_#000]" : "text-zinc-900"}>
                  {GLYPH[p]}
                </span>
              </button>
            ))}
            <button
              type="button"
              onClick={() => setPromotion(null)}
              className="flex size-14 items-center justify-center rounded-lg text-sm text-muted-foreground hover:bg-accent"
            >
              {t("cancel")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
