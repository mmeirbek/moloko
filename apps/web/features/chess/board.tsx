"use client";

import { useId } from "react";
import { Chessboard, type Arrow } from "react-chessboard";

/**
 * A read-only board (react-chessboard, MIT). Full width up to 480 px: 358 px on an iPhone 14
 * with the page's 16 px gutters. Moves are not dragged here; the game is stepped with buttons.
 */
export function ChessBoardView({
  fen,
  orientation = "white",
  arrows = [],
  highlight,
}: {
  fen: string;
  orientation?: "white" | "black";
  arrows?: Arrow[];
  highlight?: { from: string; to: string } | null;
}) {
  const id = useId();
  const squareStyles = highlight
    ? {
        [highlight.from]: { backgroundColor: "rgba(250, 204, 21, 0.45)" },
        [highlight.to]: { backgroundColor: "rgba(250, 204, 21, 0.6)" },
      }
    : {};
  return (
    <div className="w-full max-w-[480px] overflow-hidden rounded-md" data-testid="chess-board">
      <Chessboard
        options={{
          id: `board-${id}`,
          position: fen,
          boardOrientation: orientation,
          allowDragging: false,
          allowDrawingArrows: false,
          arrows,
          squareStyles,
          animationDurationInMs: 150,
        }}
      />
    </div>
  );
}
