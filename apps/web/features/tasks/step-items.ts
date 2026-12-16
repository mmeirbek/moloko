import type { EventOut, ToolCallOut, TurnOut } from "@moloko/shared-types";

import { pushedBranches, shortText } from "@/lib/notifications/text";

import { commandKind, commandProgram, GROUPABLE } from "./step-words";

/** One line of the agent's process in the chat (like Claude Code's timeline). */
export type StepItem =
  | { kind: "thought"; id: string; step: number; at: number; text: string }
  | { kind: "tool"; id: string; step: number; at: number; call: ToolCallOut }
  /** Several finished reads in a row, as one line («Прочитал 3 файла: …»). */
  | { kind: "group"; id: string; tool: string; calls: ToolCallOut[] }
  | { kind: "owner"; id: string; at: number; text: string }
  /** A step an agent CLI took (Codex or Claude Code, with its own tools in its container). */
  | { kind: "codex"; id: string; at: number; cli: "codex" | "claudeCode"; what: string; title: string; detail: string; ok: boolean; exitCode: number | null }
  | {
      kind: "plan";
      id: string;
      at: number;
      mode: string;
      summary: string;
      parts: { title: string; agent: string }[];
      /** Sprint 18: a coding plan's spec. */
      spec?: { goal: string; acceptance: string[]; out_of_scope: string[] };
    }
  /** A finished model turn («Думал 2 с»): what it got and what it said, on request. */
  | { kind: "turn"; id: string; turn: TurnOut };

export const RUNNING = new Set(["running", "pending"]);
/** Commands whose result is «worked or not» (tests, build, install, checks). */
export const CHECKS = new Set(["cmd_tests", "cmd_browserTests", "cmd_build", "cmd_install", "cmd_lint", "cmd_typecheck"]);
export const FAILED = new Set(["failed", "denied", "rejected", "expired", "unknown"]);

/** The Orchestrator's planning reply is JSON — shown as its plan instead of raw text. */
const PLAN_JSON = /^\s*(```(json)?\s*)?\{[\s\S]*"mode"\s*:/;

/** A plan event's spec (Sprint 18), or undefined. */
function specOf(value: unknown): { goal: string; acceptance: string[]; out_of_scope: string[] } | undefined {
  if (!value || typeof value !== "object") return undefined;
  const v = value as Record<string, unknown>;
  const list = (x: unknown) => (Array.isArray(x) ? x.map(String) : []);
  return { goal: String(v.goal ?? ""), acceptance: list(v.acceptance), out_of_scope: list(v.out_of_scope) };
}

/** `tasks.agentSteps.tools.<key>` and its params: what a tool call does, in a few words. */
export function stepLabel(tool: string, args: Record<string, unknown>): { key: string; params: Record<string, string> } {
  const s = (k: string, max = 70) => shortText(String(args[k] ?? ""), max);
  const file = (k: string) => shortText(String(args[k] ?? "").split("/").pop() ?? "", 60) || "?";
  const host = (k: string) => {
    try {
      return new URL(String(args[k] ?? "")).hostname;
    } catch {
      return s(k, 50);
    }
  };
  switch (tool) {
    case "fs_read":
    case "fs_edit":
    case "fs_delete":
    case "view_image":
      return { key: tool, params: { file: file("path") } };
    case "fs_write":
      return { key: args.mode === "append" ? "fs_append" : "fs_write", params: { file: file("path") } };
    case "fs_list":
      return { key: tool, params: { path: s("path", 60) || "." } };
    case "fs_grep":
      return { key: tool, params: { query: s("pattern", 60) } };
    case "fs_glob":
      return { key: tool, params: { pattern: s("pattern", 60) } };
    case "fs_move":
      return { key: tool, params: { file: file("source"), to: s("destination", 60) } };
    case "terminal_run": {
      // What the command is for, not the command (it is one click away).
      const command = String(args.command ?? "");
      return { key: `cmd_${commandKind(command)}`, params: { program: commandProgram(command) } };
    }
    case "github_checkout":
      return { key: tool, params: { repo: s("repo", 50) } };
    case "github_commit_files":
      return { key: tool, params: { repo: s("repo", 50), branch: s("branch", 40) } };
    case "github_push":
      return { key: tool, params: { repo: s("repo", 50), branch: pushedBranches(args).slice(0, 40) } };
    case "github_read_file":
    case "github_write_file":
      return { key: tool, params: { file: file("path"), repo: s("repo", 50) } };
    case "github_list_dir":
      return { key: tool, params: { path: s("path", 50) || "/", repo: s("repo", 50) } };
    case "github_create_branch":
      return { key: tool, params: { branch: s("branch", 40), repo: s("repo", 50) } };
    case "github_create_repository":
      return { key: tool, params: { repo: shortText([s("owner"), s("name")].filter(Boolean).join("/"), 50) } };
    case "github_list_issues":
    case "github_list_pulls":
    case "github_list_commits":
    case "github_create_pull_request":
      return { key: tool, params: { repo: s("repo", 50) } };
    case "github_get_issue":
    case "github_get_pull":
    case "github_update_issue":
    case "github_add_comment":
    case "github_list_pull_files":
    case "github_list_pull_comments":
    case "github_review_pull":
    case "github_update_pull":
    case "github_request_reviewers":
    case "github_merge_pull":
      return { key: tool, params: { number: s("number", 10), repo: s("repo", 50) } };
    case "github_create_issue":
    case "github_list_workflow_runs":
    case "github_get_checks":
    case "github_job_log":
    case "github_rerun_workflow":
      return { key: tool, params: { repo: s("repo", 50) } };
    case "github_api":
      return { key: tool, params: { method: s("method", 10), path: s("path", 60) } };
    case "web_search":
    case "knowledge_search":
    case "work_search":
      return { key: tool, params: { query: s("query") } };
    case "web_fetch":
    case "browser_screenshot":
      return { key: tool, params: { host: host("url") } };
    case "memory_save":
      return { key: tool, params: { title: s("title") } };
    case "agent_ask":
    case "agent_tell":
      return { key: tool, params: { agent: s("agent", 40) } };
    case "github_list_repos":
    case "agents_list":
    case "work_read":
      return { key: tool, params: {} };
    default:
      return { key: "other", params: { tool: tool.replaceAll("_", " ") } };
  }
}

/** The short bold name of a tool in a step line (`tasks.timeline.tool.<name>`). */
export function toolName(tool: string): string {
  if (tool.startsWith("github_")) return "github";
  if (tool.startsWith("fs_")) return tool;
  return ["terminal_run", "web_search", "web_fetch", "browser_screenshot", "knowledge_search", "work_search", "work_read", "memory_save", "agent_ask", "agent_tell", "agents_list", "view_image"].includes(tool)
    ? tool
    : "other";
}

export function firstLine(text: string | null | undefined, max = 110): string {
  const line = (text ?? "").split("\n").find((l) => l.trim()) ?? "";
  return shortText(line, max);
}

/** Merge finished reads of one kind in a row into one line; the step running now stays its
 *  own line, so it can say what the agent does at this moment. Pure: tested. */
export function groupReads<T extends { kind: string }>(items: T[], callOf: (item: T) => ToolCallOut | null): (T | { kind: "group"; id: string; tool: string; calls: ToolCallOut[] })[] {
  const out: (T | { kind: "group"; id: string; tool: string; calls: ToolCallOut[] })[] = [];
  let run: ToolCallOut[] = [];
  let first: T | null = null;
  const flush = () => {
    if (run.length > 1) out.push({ kind: "group", id: `group:${run[0]!.id}`, tool: run[0]!.tool_name, calls: run });
    else if (first) out.push(first);
    run = [];
    first = null;
  };
  for (const item of items) {
    const call = callOf(item);
    const groupable = call && GROUPABLE.has(call.tool_name) && !RUNNING.has(call.status) && !FAILED.has(call.status) && !call.is_error;
    if (groupable && run.length > 0 && run[0]!.tool_name === call.tool_name) {
      run.push(call);
      continue;
    }
    flush();
    if (groupable) {
      run = [call];
      first = item;
    } else out.push(item);
  }
  flush();
  return out;
}

/** What came out, in one line: for a command its first output line («exit code 0» only when
 *  it printed nothing), otherwise the first line of the result. */
export function outputPreview(tool: string, result: string | null | undefined): string {
  if (tool !== "terminal_run" || !result) return firstLine(result);
  const lines = result.split("\n");
  const status = lines[0] ?? "";
  const out = lines.slice(1).find((l) => l.trim() && !/^--- (stdout|stderr) ---$/.test(l.trim()));
  return out ? firstLine(out) : firstLine(status);
}

/** Seconds a turn took (null while it runs or when the times are unknown). */
export function turnSeconds(turn: Pick<TurnOut, "started_at" | "finished_at">): number | null {
  if (!turn.started_at || !turn.finished_at) return null;
  const ms = new Date(turn.finished_at).getTime() - new Date(turn.started_at).getTime();
  return ms >= 0 ? Math.round(ms / 100) / 10 : null;
}

const time = (iso: string | null | undefined) => (iso ? Date.parse(iso) : Number.NaN);

/** The step and the time of a line, for placing a model turn before what it did. */
function placeOf(item: StepItem): { step: number | null; at: number } {
  if (item.kind === "group") return { step: item.calls[0]!.step, at: time(item.calls[0]!.created_at) };
  if (item.kind === "turn") return { step: null, at: time(item.turn.started_at) };
  return { step: item.kind === "thought" || item.kind === "tool" ? item.step : null, at: item.at };
}

/**
 * The agent's process as one timeline: its notes, tool calls (finished reads of a kind merged),
 * Codex / Claude Code steps, the plan, the owner's notes — and before each step the model turn
 * that decided it («Думал 2 с»). A turn goes before the first line of its step, a CLI turn (no
 * step) before the first line that came after it started, an unplaced one at the end. Pure: tested.
 */
export function buildItems({
  events,
  calls,
  turns,
  result,
}: {
  events: EventOut[] | undefined;
  calls: ToolCallOut[] | undefined;
  turns?: TurnOut[] | undefined;
  /** The final answer is shown on its own: not repeated as a step. */
  result?: string | null;
}): StepItem[] {
  const out: StepItem[] = [];
  const byStep = new Map<number, ToolCallOut[]>();
  for (const c of calls ?? []) byStep.set(c.step, [...(byStep.get(c.step) ?? []), c]);
  const placed = new Set<string>();
  const tool = (c: ToolCallOut): StepItem => ({ kind: "tool", id: c.id, step: c.step, at: time(c.created_at), call: c });
  for (const e of events ?? []) {
    const p = e.payload as Record<string, unknown>;
    const at = time(e.timestamp);
    if (e.type === "agent.message" && p.kind === "plan") {
      const parts = Array.isArray(p.subtasks) ? (p.subtasks as { title?: string; agent?: string }[]) : [];
      out.push({
        kind: "plan",
        id: e.id,
        at,
        mode: String(p.mode ?? ""),
        summary: String(p.summary ?? ""),
        parts: parts.map((s) => ({ title: String(s.title ?? ""), agent: String(s.agent ?? "") })),
        spec: specOf(p.spec),
      });
    } else if (e.type === "agent.message" && p.kind === undefined && typeof p.step === "number") {
      const text = String(p.text ?? "").trim();
      const isAnswer = Boolean(result && text === result.trim());
      if (text && !isAnswer && !PLAN_JSON.test(text)) out.push({ kind: "thought", id: e.id, step: p.step, at, text });
      for (const c of byStep.get(p.step) ?? []) {
        out.push(tool(c));
        placed.add(c.id);
      }
    } else if (e.type === "task.owner_message") {
      out.push({ kind: "owner", id: e.id, at, text: String(p.text ?? "") });
    } else if (e.type === "agent.codex_step") {
      out.push({
        kind: "codex",
        id: e.id,
        at,
        cli: p.runtime === "claude_code" ? "claudeCode" : "codex",
        what: String(p.kind ?? ""),
        title: String(p.title ?? ""),
        detail: String(p.detail ?? ""),
        ok: p.ok !== false,
        exitCode: typeof p.exit_code === "number" ? p.exit_code : null,
      });
    }
  }
  // calls whose step event is not loaded yet (e.g. the history is still on its way)
  for (const c of calls ?? []) if (!placed.has(c.id)) out.push(tool(c));
  const grouped = groupReads(out, (i) => (i.kind === "tool" ? i.call : null)) as StepItem[];

  const finished = (turns ?? []).filter((t) => t.status !== "running").sort((a, b) => a.ordinal - b.ordinal);
  if (finished.length === 0) return grouped;
  const before = new Map<number, StepItem[]>();
  const tail: StepItem[] = [];
  for (const turn of finished) {
    const started = time(turn.started_at);
    const index = grouped.findIndex((item) => {
      const place = placeOf(item);
      if (turn.step != null) return place.step === turn.step;
      return !Number.isNaN(started) && place.at >= started && item.kind !== "owner";
    });
    const row: StepItem = { kind: "turn", id: `turn:${turn.id}`, turn };
    if (index < 0) tail.push(row);
    else before.set(index, [...(before.get(index) ?? []), row]);
  }
  return [...grouped.flatMap((item, i) => [...(before.get(i) ?? []), item]), ...tail];
}

/** A stretch of work between the owner's notes (folded into «N шагов» once finished), or one
 *  owner note (always shown: it is a message of the conversation). */
export type StepSegment =
  | { kind: "steps"; id: string; items: StepItem[]; steps: number; failed: number; seconds: number }
  | { kind: "owner"; id: string; item: StepItem & { kind: "owner" } };

/** When a line started and ended (ms; NaN when unknown). */
function spanOf(item: StepItem): [number, number] {
  switch (item.kind) {
    case "tool":
      return [time(item.call.started_at ?? item.call.created_at), time(item.call.finished_at ?? item.call.created_at)];
    case "group":
      return [time(item.calls[0]!.created_at), time(item.calls.at(-1)!.finished_at ?? item.calls.at(-1)!.created_at)];
    case "turn":
      return [time(item.turn.started_at), time(item.turn.finished_at ?? item.turn.started_at)];
    default:
      return [item.at, item.at];
  }
}

const isFailed = (c: ToolCallOut) => FAILED.has(c.status) || c.is_error;

/**
 * Cut the timeline at the owner's notes; count each stretch's steps (actions: tool calls, CLI
 * steps; words and model turns are not steps), its failures and how long it took. Pure: tested.
 */
export function segmentItems(items: StepItem[]): StepSegment[] {
  const out: StepSegment[] = [];
  let current: StepItem[] = [];
  const flush = () => {
    if (current.length === 0) return;
    let steps = 0;
    let failed = 0;
    let start = Number.NaN;
    let end = Number.NaN;
    for (const item of current) {
      if (item.kind === "tool") {
        steps += 1;
        if (isFailed(item.call)) failed += 1;
      } else if (item.kind === "group") steps += item.calls.length;
      else if (item.kind === "codex") {
        steps += 1;
        if (!item.ok) failed += 1;
      }
      const [a, b] = spanOf(item);
      if (!Number.isNaN(a) && !(a >= start)) start = a;
      if (!Number.isNaN(b) && !(b <= end)) end = b;
    }
    const seconds = Number.isNaN(start) || Number.isNaN(end) ? 0 : Math.max(0, Math.round((end - start) / 1000));
    out.push({ kind: "steps", id: `seg:${current[0]!.id}`, items: current, steps, failed, seconds });
    current = [];
  };
  for (const item of items) {
    if (item.kind === "owner") {
      flush();
      out.push({ kind: "owner", id: item.id, item });
    } else current.push(item);
  }
  flush();
  return out;
}

/** A command's output for the OUT box: what it printed, without the sandbox's «exit code 0» and
 *  «--- stdout ---» framing (a non-zero exit code stays, on top). Other tools: as is. Pure: tested. */
export function boxOutput(tool: string, result: string | null | undefined): string {
  if (!result || tool !== "terminal_run") return result ?? "";
  const lines = result.split("\n");
  const out: string[] = [];
  lines.forEach((line, i) => {
    const marker = line.trim().match(/^--- (stdout|stderr) ---$/);
    if (i === 0 && /^exit code 0$/.test(line.trim())) return;
    if (marker) {
      if (marker[1] === "stderr" && out.length > 0) out.push("");
      return;
    }
    out.push(line);
  });
  while (out.length > 0 && !out[0]!.trim()) out.shift();
  return out.join("\n");
}
