import { describe, expect, it } from "vitest";

import { boardBlock, fenAt, moveNumber, replay, squaresOf, START_FEN } from "./chess-logic";

describe("chess blocks in chat", () => {
  it("draws a legal FEN and a legal PGN", () => {
    const fen = boardBlock("fen", "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3\n");
    expect(fen).toMatchObject({ kind: "fen" });
    const pgn = boardBlock("pgn", "1. e4 e5 2. Nf3 Nc6");
    expect(pgn?.kind).toBe("pgn");
    if (pgn?.kind === "pgn") expect(pgn.game.plies.map((p) => p.san)).toEqual(["e4", "e5", "Nf3", "Nc6"]);
  });

  it("leaves anything chess.js rejects as code", () => {
    expect(boardBlock("fen", "not a position")).toBeNull();
    expect(boardBlock("fen", "8/8/8/8/8/8/8/8 w - - 0 1")).toBeNull(); // no kings
    expect(boardBlock("pgn", "1. e4 e5 2. Ke3 Qxh1")).toBeNull();
    expect(boardBlock("pgn", "")).toBeNull();
    expect(boardBlock("python", "print(1)")).toBeNull();
  });
});

describe("replaying a game", () => {
  const game = replay("1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0")!;

  it("gives the position after every move", () => {
    expect(game.startFen).toBe(START_FEN);
    expect(game.plies).toHaveLength(7);
    expect(fenAt(game, 0)).toBe(START_FEN);
    expect(fenAt(game, 7)).toBe(game.plies[6]!.fen);
    expect(fenAt(game, 99)).toBe(game.plies[6]!.fen);
  });

  it("numbers moves and finds the squares of a SAN move", () => {
    expect(moveNumber(1)).toBe("1.");
    expect(moveNumber(46)).toBe("23…");
    expect(squaresOf(START_FEN, "Nf3")).toEqual({ from: "g1", to: "f3" });
    expect(squaresOf(START_FEN, "Nf6")).toBeNull();
  });
});
