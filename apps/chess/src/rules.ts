// Chess rules through chess.js (BSD-2-Clause): PGN parsing, SAN/UCI, simple position facts.
import { Chess, type Color, type PieceSymbol, type Square } from "chess.js";

const VALUE: Record<PieceSymbol, number> = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };

export interface Ply {
  ply: number; // 1 = White's first move
  color: Color;
  san: string;
  uci: string;
  fen_before: string;
  fen_after: string;
  clock_ms: number | null; // the mover's clock after the move ([%clk] in the PGN)
  material: number; // White minus Black after the move, in pawns
  hanging: string[]; // the mover's pieces left en prise after the move ("Nd5")
  check: boolean;
}

export interface ParsedGame {
  headers: Record<string, string>;
  start_fen: string;
  final_fen: string;
  plies: Ply[];
  over: "checkmate" | "stalemate" | "draw" | null;
}

export class RulesError extends Error {}

function uciOf(move: { from: string; to: string; promotion?: string }): string {
  return move.from + move.to + (move.promotion ?? "");
}

function material(chess: Chess): number {
  let sum = 0;
  for (const row of chess.board()) {
    for (const piece of row) {
      if (piece) sum += piece.color === "w" ? VALUE[piece.type] : -VALUE[piece.type];
    }
  }
  return sum;
}

/** The pieces of `color` that the other side can take with profit: undefended, or attacked by a cheaper piece. */
export function hangingPieces(chess: Chess, color: Color): string[] {
  const enemy: Color = color === "w" ? "b" : "w";
  const out: string[] = [];
  for (const row of chess.board()) {
    for (const piece of row) {
      if (!piece || piece.color !== color || piece.type === "k") continue;
      const square = piece.square as Square;
      const attackers = chess.attackers(square, enemy);
      if (attackers.length === 0) continue;
      const defended = chess.isAttacked(square, color);
      const cheapest = Math.min(...attackers.map((s) => VALUE[chess.get(s)?.type ?? "k"] || 100));
      if (!defended || cheapest < VALUE[piece.type]) {
        out.push((piece.type === "p" ? "" : piece.type.toUpperCase()) + square);
      }
    }
  }
  return out;
}

function gameOver(chess: Chess): ParsedGame["over"] {
  if (chess.isCheckmate()) return "checkmate";
  if (chess.isStalemate()) return "stalemate";
  if (chess.isDraw()) return "draw";
  return null;
}

const CLOCK = /\[%clk\s+(\d+):(\d{1,2}):(\d{1,2}(?:\.\d+)?)\]/;

/** Parse a PGN (one game). Comments are only read for [%clk]; they are never returned. */
export function parsePgn(pgn: string): ParsedGame {
  const chess = new Chess();
  try {
    chess.loadPgn(pgn);
  } catch (error) {
    throw new RulesError(`illegal or unreadable PGN: ${(error as Error).message.slice(0, 200)}`);
  }
  const headers = chess.getHeaders();
  const clocks = new Map<string, number>();
  for (const { fen, comment } of chess.getComments()) {
    const m = CLOCK.exec(comment);
    if (m) clocks.set(fen, (Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3])) * 1000);
  }
  const history = chess.history({ verbose: true });
  const startFen = history[0]?.before ?? chess.fen();
  const replay = new Chess(startFen);
  const plies: Ply[] = history.map((move, index) => {
    replay.move(move.san);
    return {
      ply: index + 1,
      color: move.color,
      san: move.san,
      uci: uciOf(move),
      fen_before: move.before,
      fen_after: move.after,
      clock_ms: clocks.get(move.after) ?? null,
      material: material(replay),
      hanging: hangingPieces(replay, move.color),
      check: replay.inCheck(),
    };
  });
  return { headers, start_fen: startFen, final_fen: chess.fen(), plies, over: gameOver(chess) };
}

/** UCI moves from a position → SAN; stops at the first move that is not legal there. */
export function sanLine(fen: string, uciMoves: string[]): string[] {
  const chess = new Chess(fen);
  const out: string[] = [];
  for (const uci of uciMoves) {
    try {
      const move = chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
      out.push(move.san);
    } catch {
      break;
    }
  }
  return out;
}

export interface PositionInfo {
  fen: string;
  turn: Color;
  over: ParsedGame["over"];
}

/** A FEN checked by chess.js, or a RulesError. */
export function position(fen: string): PositionInfo {
  let chess: Chess;
  try {
    chess = new Chess(fen);
  } catch (error) {
    throw new RulesError(`invalid FEN: ${(error as Error).message.slice(0, 200)}`);
  }
  return { fen: chess.fen(), turn: chess.turn(), over: gameOver(chess) };
}
