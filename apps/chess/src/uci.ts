// UCI engines over stdin/stdout: Stockfish for analysis, Lc0 with a Maia network for the
// human-like opponent. Both (GPL-3.0) run as separate programs; this code only speaks their text
// protocol, nothing of them is copied or linked.
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createInterface } from "node:readline";

export interface InfoLine {
  multipv: number;
  depth: number;
  cp: number | null; // from the side to move
  mate: number | null; // moves to mate from the side to move; negative = getting mated
  pv: string[]; // UCI moves
}

/** One `info` line of a search, or null when it carries no scored line (currmove, string…). */
export function parseInfo(line: string): InfoLine | null {
  const parts = line.trim().split(/\s+/);
  if (parts[0] !== "info") return null;
  const out: InfoLine = { multipv: 1, depth: 0, cp: null, mate: null, pv: [] };
  let scored = false;
  for (let i = 1; i < parts.length; i++) {
    const key = parts[i];
    if (key === "multipv") out.multipv = Number(parts[++i]);
    else if (key === "depth") out.depth = Number(parts[++i]);
    else if (key === "score") {
      const kind = parts[++i];
      const value = Number(parts[++i]);
      if (kind === "cp") out.cp = value;
      else if (kind === "mate") out.mate = value;
      scored = true;
      // Bounds are interim results of an aspiration window: ignore that line.
      if (parts[i + 1] === "lowerbound" || parts[i + 1] === "upperbound") return null;
    } else if (key === "pv") {
      out.pv = parts.slice(i + 1);
      break;
    } else if (key === "string") return null;
  }
  return scored && out.pv.length > 0 ? out : null;
}

export interface SearchLimit {
  nodes?: number;
  movetimeMs?: number;
}

/** A weaker engine for play (#127): Stockfish's `Skill Level` (0–20) or `UCI_Elo`. */
export interface Strength {
  skill?: number;
  elo?: number;
}

export interface SearchResult {
  lines: InfoLine[]; // by multipv rank, best first
  bestmove: string | null;
}

export interface EngineOptions {
  path: string;
  threads: number;
  hashMb?: number; // Stockfish's hash table; Lc0 has no such option
}

/** One long-lived engine process; one search at a time (the pool guarantees it). */
export class Engine {
  private proc: ChildProcessWithoutNullStreams | null = null;
  private waiters: Array<{ test: (line: string) => boolean; resolve: (line: string) => void }> = [];
  private listener: ((line: string) => void) | null = null;
  private multipv = 1;
  private strength = "full";
  private sent = new Map<string, string>();
  private readonly options: EngineOptions;

  constructor(options: EngineOptions) {
    this.options = options;
  }

  private waitFor(test: (line: string) => boolean, timeoutMs: number): Promise<string> {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.waiters = this.waiters.filter((w) => w.resolve !== done);
        reject(new Error("engine did not answer"));
      }, timeoutMs);
      const done = (line: string) => {
        clearTimeout(timer);
        resolve(line);
      };
      this.waiters.push({ test, resolve: done });
    });
  }

  private send(command: string): void {
    this.proc?.stdin.write(command + "\n");
  }

  async start(): Promise<void> {
    const proc = spawn(this.options.path, [], { stdio: ["pipe", "pipe", "pipe"] });
    this.proc = proc;
    this.multipv = 1;
    this.strength = "full";
    this.sent = new Map();
    proc.on("exit", () => {
      if (this.proc === proc) this.proc = null;
    });
    proc.stderr.resume();
    createInterface({ input: proc.stdout }).on("line", (line) => {
      this.listener?.(line);
      const hit = this.waiters.find((w) => w.test(line));
      if (hit) {
        this.waiters = this.waiters.filter((w) => w !== hit);
        hit.resolve(line);
      }
    });
    this.send("uci");
    await this.waitFor((l) => l === "uciok", 10_000);
    this.send(`setoption name Threads value ${this.options.threads}`);
    if (this.options.hashMb) this.send(`setoption name Hash value ${this.options.hashMb}`);
    await this.ready();
  }

  /** Set a UCI option (e.g. Lc0's `WeightsFile`) unless it already has this value. */
  async setOption(name: string, value: string): Promise<void> {
    if (!this.proc) await this.start();
    if (this.sent.get(name) === value) return;
    this.send(`setoption name ${name} value ${value}`);
    this.sent.set(name, value);
    await this.ready();
  }

  private async ready(): Promise<void> {
    this.send("isready");
    await this.waitFor((l) => l === "readyok", 30_000);
  }

  get alive(): boolean {
    return this.proc !== null;
  }

  kill(): void {
    this.proc?.kill("SIGKILL");
    this.proc = null;
  }

  async newGame(): Promise<void> {
    if (!this.proc) await this.start();
    this.send("ucinewgame");
    await this.ready();
  }

  /** Full strength unless `strength` asks otherwise; analysis never inherits a weak setting. */
  private setStrength(strength: Strength | undefined): void {
    const key = strength?.elo ? `elo:${strength.elo}` : strength?.skill != null ? `skill:${strength.skill}` : "full";
    if (key === this.strength) return;
    this.send(`setoption name UCI_LimitStrength value ${strength?.elo ? "true" : "false"}`);
    if (strength?.elo) this.send(`setoption name UCI_Elo value ${strength.elo}`);
    this.send(`setoption name Skill Level value ${strength?.skill ?? 20}`);
    this.strength = key;
  }

  /** Search one position. `deadline` is absolute (ms since epoch): past it the search is stopped. */
  async search(
    fen: string,
    multipv: number,
    limit: SearchLimit,
    deadline: number,
    strength?: Strength,
  ): Promise<SearchResult> {
    if (!this.proc) await this.start();
    this.setStrength(strength);
    if (multipv !== this.multipv) {
      this.send(`setoption name MultiPV value ${multipv}`);
      this.multipv = multipv;
    }
    this.send(`position fen ${fen}`);
    const lines = new Map<number, InfoLine>();
    this.listener = (line) => {
      const info = parseInfo(line);
      if (info) lines.set(info.multipv, info);
    };
    const go = limit.nodes ? `go nodes ${Math.round(limit.nodes)}` : `go movetime ${Math.round(limit.movetimeMs ?? 1000)}`;
    const finished = this.waitFor((l) => l.startsWith("bestmove"), Math.max(1, deadline - Date.now()) + 5_000);
    const stopTimer = setTimeout(() => this.send("stop"), Math.max(0, deadline - Date.now()));
    this.send(go);
    try {
      const best = await finished;
      return {
        lines: [...lines.values()].sort((a, b) => a.multipv - b.multipv),
        bestmove: best.split(/\s+/)[1] ?? null,
      };
    } catch (error) {
      this.kill(); // a hung engine is replaced on the next search
      throw error;
    } finally {
      clearTimeout(stopTimer);
      this.listener = null;
    }
  }
}

/** A fixed number of engines; a request waits for a free one. */
export class EnginePool {
  private readonly free: Engine[];
  private readonly queue: Array<(engine: Engine) => void> = [];

  constructor(engines: Engine[]) {
    this.free = [...engines];
  }

  async use<T>(work: (engine: Engine) => Promise<T>): Promise<T> {
    const engine = this.free.pop() ?? (await new Promise<Engine>((resolve) => this.queue.push(resolve)));
    try {
      return await work(engine);
    } finally {
      const next = this.queue.shift();
      if (next) next(engine);
      else this.free.push(engine);
    }
  }
}
