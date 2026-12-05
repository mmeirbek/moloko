// moloko's `chess` service: chess.js for the rules, Stockfish for the evaluations, Lc0 with the
// Maia networks for an opponent that plays like a human of a given rating.
// Only the backend and the worker reach it (internal network, a bearer token). It has no
// internet, no volumes and no secrets of its own. Run with Node ≥ 22.18 (types are stripped).
//
//   GET  /health                              → {status, engines, maia: [ratings]}
//   POST /v1/pgn/parse {pgn}                  → headers + plies with FENs and facts
//   POST /v1/eval {fens[], multipv, nodes | movetime_ms} → engine lines per position
//   POST /v1/facts {items: [{fen, uci?}]}     → tactical facts of a move, or of a position
//   POST /v1/play {fen, maia}                 → Maia's move for that rating (1 node: pure policy)
//   POST /v1/play {fen, nodes, skill? | elo?} → Stockfish's move at a chosen strength
//
// Scores are from White's point of view (cp = centipawns, mate = moves; + is good for White).
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { timingSafeEqual } from "node:crypto";
import { readdirSync } from "node:fs";
import { join } from "node:path";

import { parsePgn, position, RulesError, sanLine } from "./rules.ts";
import { moveFacts, positionFacts } from "./tactics.ts";
import { Engine, EnginePool, type Strength } from "./uci.ts";

const env = (name: string, fallback: string) => process.env[name] ?? fallback;
const num = (name: string, fallback: number) => Number(process.env[name] ?? fallback);

const PORT = num("CHESS_PORT", 8097);
const TOKEN = env("CHESS_SERVICE_TOKEN", "");
const MAX_BODY = 1_000_000;
const MAX_POSITIONS = num("CHESS_MAX_POSITIONS", 700);
const MAX_NODES = num("CHESS_MAX_NODES", 20_000_000);
const MAX_MOVETIME_MS = num("CHESS_MAX_MOVETIME_MS", 5_000);
const MAX_FACTS = 20;
const TIMEOUT_MS = num("CHESS_REQUEST_TIMEOUT_SECONDS", 300) * 1000;

const engines = Array.from(
  { length: Math.max(1, num("CHESS_ENGINE_PROCESSES", 1)) },
  () => new Engine({ path: env("CHESS_ENGINE_PATH", "stockfish"), threads: num("CHESS_ENGINE_THREADS", 3), hashMb: num("CHESS_ENGINE_HASH_MB", 256) }),
);
const pool = new EnginePool(engines);

// Maia: one Lc0 process (started on the first move), its network switched per rating. A network
// is ~1.3 MB and one position is one forward pass, so a single process and thread is plenty.
const MAIA_DIR = env("CHESS_MAIA_DIR", "/opt/maia");
const maiaWeights = new Map<number, string>();
try {
  for (const name of readdirSync(MAIA_DIR)) {
    const m = /^maia-(\d{4})\.pb\.gz$/.exec(name);
    if (m) maiaWeights.set(Number(m[1]), join(MAIA_DIR, name));
  }
} catch {
  // no Maia in this install: /v1/play only answers with Stockfish
}
const maiaEngine = new Engine({ path: env("CHESS_MAIA_PATH", "lc0"), threads: 1 });
const maiaPool = new EnginePool([maiaEngine]);

class HttpError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function authorized(req: IncomingMessage): boolean {
  if (!TOKEN) return false; // no token configured = nobody gets in
  const given = Buffer.from(req.headers.authorization ?? "");
  const expected = Buffer.from(`Bearer ${TOKEN}`);
  return given.length === expected.length && timingSafeEqual(given, expected);
}

async function readJson(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > MAX_BODY) throw new HttpError(413, "body too large");
    chunks.push(chunk as Buffer);
  }
  try {
    const value: unknown = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
    if (typeof value === "object" && value !== null && !Array.isArray(value)) return value as Record<string, unknown>;
  } catch {
    // fall through
  }
  throw new HttpError(400, "expected a JSON object");
}

function send(res: ServerResponse, status: number, body: unknown): void {
  const text = JSON.stringify(body);
  res.writeHead(status, { "content-type": "application/json", "content-length": Buffer.byteLength(text) });
  res.end(text);
}

interface EvalLine {
  rank: number;
  cp: number | null;
  mate: number | null;
  uci: string;
  san: string;
  pv_uci: string[];
  pv_san: string[];
}

async function evaluate(body: Record<string, unknown>): Promise<unknown> {
  const fens = body.fens;
  if (!Array.isArray(fens) || fens.length === 0 || fens.length > MAX_POSITIONS || !fens.every((f) => typeof f === "string")) {
    throw new HttpError(400, `fens: 1 to ${MAX_POSITIONS} FEN strings`);
  }
  const multipv = Math.min(5, Math.max(1, Math.trunc(Number(body.multipv ?? 1))));
  const nodes = body.nodes == null ? undefined : Math.min(MAX_NODES, Math.max(1000, Math.trunc(Number(body.nodes))));
  const movetimeMs =
    body.movetime_ms == null ? undefined : Math.min(MAX_MOVETIME_MS, Math.max(50, Math.trunc(Number(body.movetime_ms))));
  if (!nodes && !movetimeMs) throw new HttpError(400, "give nodes or movetime_ms");
  const checked = fens.map((f: string) => position(f));
  const deadline = Date.now() + TIMEOUT_MS;
  return pool.use(async (engine) => {
    await engine.newGame();
    const results = [];
    for (const info of checked) {
      if (info.over) {
        results.push({ fen: info.fen, over: info.over, depth: 0, lines: [] });
        continue;
      }
      if (Date.now() >= deadline) throw new HttpError(504, "the request took too long");
      const found = await engine.search(info.fen, multipv, nodes ? { nodes } : { movetimeMs }, deadline);
      const sign = info.turn === "w" ? 1 : -1;
      const lines: EvalLine[] = found.lines.map((l, i) => {
        const pvSan = sanLine(info.fen, l.pv);
        return {
          rank: i + 1,
          cp: l.cp === null ? null : sign * l.cp,
          mate: l.mate === null ? null : sign * l.mate,
          uci: l.pv[0] ?? "",
          san: pvSan[0] ?? "",
          pv_uci: l.pv.slice(0, pvSan.length).slice(0, 12),
          pv_san: pvSan.slice(0, 12),
        };
      });
      results.push({ fen: info.fen, over: null, depth: found.lines[0]?.depth ?? 0, lines });
    }
    return { positions: results };
  });
}

function facts(body: Record<string, unknown>): unknown {
  const items = body.items;
  if (!Array.isArray(items) || items.length === 0 || items.length > MAX_FACTS) {
    throw new HttpError(400, `items: 1 to ${MAX_FACTS} {fen, uci?} objects`);
  }
  return {
    items: items.map((item: unknown) => {
      const { fen, uci } = (item ?? {}) as { fen?: unknown; uci?: unknown };
      if (typeof fen !== "string") throw new HttpError(400, "items[].fen: a FEN string");
      if (uci == null) return { position: positionFacts(fen) };
      if (typeof uci !== "string" || !/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(uci)) throw new HttpError(400, "items[].uci: a UCI move");
      return { move: moveFacts(fen, uci) };
    }),
  };
}

function playedMove(fen: string, uci: string | null) {
  if (!uci || uci === "(none)") throw new HttpError(422, "no legal move");
  const move = moveFacts(fen, uci);
  return { uci: move.uci, san: move.san, fen_after: move.fen_after, over: move.over };
}

/** The opponent's move. With `maia`, Maia of that rating band plays it the way Maia is meant to
 * be used: one node, i.e. the network's most likely human move, no search. Otherwise Stockfish,
 * weaker by `Skill Level` or `UCI_Elo`, always within `nodes`. */
async function play(body: Record<string, unknown>): Promise<unknown> {
  if (typeof body.fen !== "string") throw new HttpError(400, "fen: a FEN string");
  const info = position(body.fen);
  if (info.over) throw new HttpError(422, "the game is over in this position");
  if (body.maia != null) {
    const weights = maiaWeights.get(Math.trunc(Number(body.maia)));
    if (!weights) throw new HttpError(400, `maia: one of ${[...maiaWeights.keys()].join(", ") || "(none installed)"}`);
    const deadline = Date.now() + TIMEOUT_MS;
    return maiaPool.use(async (engine) => {
      // Lc0's position cache (2M entries, ~90 MB) is useless at one node per move.
      await engine.setOption("NNCacheSize", "1000");
      await engine.setOption("WeightsFile", weights);
      const found = await engine.search(info.fen, 1, { nodes: 1 }, deadline);
      return playedMove(info.fen, found.bestmove);
    });
  }
  const nodes = Math.min(MAX_NODES, Math.max(1000, Math.trunc(Number(body.nodes ?? 200_000))));
  const strength: Strength = {};
  if (body.elo != null) strength.elo = Math.min(3190, Math.max(1320, Math.trunc(Number(body.elo))));
  else if (body.skill != null) strength.skill = Math.min(20, Math.max(0, Math.trunc(Number(body.skill))));
  const deadline = Date.now() + TIMEOUT_MS;
  return pool.use(async (engine) => {
    const found = await engine.search(info.fen, 1, { nodes }, deadline, strength);
    return playedMove(info.fen, found.bestmove);
  });
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const path = (req.url ?? "/").split("?")[0];
  if (req.method === "GET" && path === "/health") {
    send(res, 200, { status: "ok", engines: engines.length, maia: [...maiaWeights.keys()].sort() });
    return;
  }
  if (!authorized(req)) throw new HttpError(401, "unauthorized");
  if (req.method === "POST" && path === "/v1/pgn/parse") {
    const body = await readJson(req);
    if (typeof body.pgn !== "string" || !body.pgn.trim()) throw new HttpError(400, "pgn: a PGN string");
    send(res, 200, parsePgn(body.pgn));
    return;
  }
  if (req.method === "POST" && path === "/v1/facts") {
    send(res, 200, facts(await readJson(req)));
    return;
  }
  if (req.method === "POST" && path === "/v1/play") {
    send(res, 200, await play(await readJson(req)));
    return;
  }
  if (req.method === "POST" && path === "/v1/eval") {
    send(res, 200, await evaluate(await readJson(req)));
    return;
  }
  throw new HttpError(404, "not found");
}

const server = createServer((req, res) => {
  handle(req, res).catch((error: unknown) => {
    const status = error instanceof HttpError ? error.status : error instanceof RulesError ? 422 : 500;
    const message = status === 500 ? "engine error" : (error as Error).message;
    if (status === 500) console.error("chess_request_failed", (error as Error).message);
    if (!res.headersSent) send(res, status, { error: message });
    else res.end();
  });
});

server.listen(PORT, "0.0.0.0", () => console.log(`chess service on :${PORT}, ${engines.length} engine(s), Maia: ${[...maiaWeights.keys()].sort().join(" ") || "none"}`));
for (const signal of ["SIGTERM", "SIGINT"] as const) {
  process.on(signal, () => {
    for (const engine of [...engines, maiaEngine]) engine.kill();
    server.close(() => process.exit(0));
  });
}
