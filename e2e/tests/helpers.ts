import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const OWNER = {
  username: process.env.E2E_USERNAME ?? "owner",
  password: process.env.E2E_PASSWORD ?? "e2e owner password 123",
};

/** Page errors and CSP violations must never happen. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => {
    if (m.type() === "error" && /Content Security Policy|Refused to/.test(m.text())) errors.push(m.text());
  });
  return errors;
}

export async function csrf(request: APIRequestContext): Promise<string> {
  const resp = await request.get("/api/v1/auth/csrf");
  return (await resp.json()).csrf_token as string;
}

export async function api<T = unknown>(
  request: APIRequestContext,
  method: "GET" | "POST" | "PATCH" | "PUT" | "DELETE",
  path: string,
  data?: unknown,
): Promise<T> {
  const headers: Record<string, string> = method === "GET" ? {} : { "X-CSRF-Token": await csrf(request) };
  const resp = await request.fetch(`/api/v1${path}`, { method, data, headers });
  expect(resp.ok(), `${method} ${path}: ${resp.status()} ${await resp.text()}`).toBeTruthy();
  return (resp.status() === 204 ? undefined : await resp.json()) as T;
}

export type CliAgent = { id: string; name: string; runtime: string; permissions: Record<string, unknown> };

/** One of the two agents (Claude Code, Codex). The E2E stack has neither CLI signed in, so its
 *  tasks run on the offline mock model (the backend's fallback with ENABLE_MOCK_PROVIDER). */
export async function cliAgent(request: APIRequestContext, runtime: "claude_code" | "codex" = "claude_code"): Promise<CliAgent> {
  const agents = await api<CliAgent[]>(request, "GET", "/agents");
  const agent = agents.find((a) => a.runtime === runtime);
  expect(agent, `no ${runtime} agent in GET /agents`).toBeTruthy();
  return agent!;
}

export const unique = (prefix: string) => `${prefix} ${Date.now().toString().slice(-6)}`;
