// Chess helpers for the web (chess.js, BSD-2-Clause): replaying a game and reading a ```fen /
// ```pgn block from a chat answer. Everything that comes from a model or another site is checked
// by chess.js; what does not parse is shown as plain text.
import { Chess } from "chess.js";

export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export interface ReplayPly {
  ply: number; // 1 = White's first move
  san: string;
  from: string;
  to: string;
  fen: string; // after the move
}

export interface Replay {
  startFen: string;
  plies: ReplayPly[];
}

/** A PGN → the position after every move, or null when chess.js cannot read it. */
export function replay(pgn: string): Replay | null {
  const chess = new Chess();
  try {
    chess.loadPgn(pgn);
  } catch {
    return null;
  }
  const history = chess.history({ verbose: true });
  return {
    startFen: history[0]?.before ?? chess.fen(),
    plies: history.map((m, i) => ({ ply: i + 1, san: m.san, from: m.from, to: m.to, fen: m.after })),
  };
}

/** A FEN checked by chess.js (normalised), or null. */
export function validFen(text: string): string | null {
  const fen = text.trim().split("\n")[0]?.trim() ?? "";
  if (!fen) return null;
  try {
    return new Chess(fen).fen();
  } catch {
    return null;
  }
}

export type BoardBlock = { kind: "fen"; fen: string } | { kind: "pgn"; game: Replay };

/** A fenced code block in a chat answer → a board to draw, or null (show the code). */
export function boardBlock(language: string, code: string): BoardBlock | null {
  if (language === "fen") {
    const fen = validFen(code);
    return fen ? { kind: "fen", fen } : null;
  }
  if (language === "pgn") {
    const game = replay(code);
    return game && game.plies.length > 0 ? { kind: "pgn", game } : null;
  }
  return null;
}

/** "23." for White's 23rd move (ply 45), "23…" for Black's (ply 46). */
export function moveNumber(ply: number): string {
  const n = Math.ceil(ply / 2);
  return ply % 2 === 1 ? `${n}.` : `${n}…`;
}

/** The FEN shown at `ply` (0 = the start position). */
export function fenAt(game: Replay, ply: number): string {
  if (ply <= 0) return game.startFen;
  return game.plies[Math.min(ply, game.plies.length) - 1]?.fen ?? game.startFen;
}

/** A SAN move from a position → its from/to squares (for an arrow), or null if not legal there. */
export function squaresOf(fen: string, san: string): { from: string; to: string } | null {
  try {
    const move = new Chess(fen).move(san);
    return { from: move.from, to: move.to };
  } catch {
    return null;
  }
}
