import type { GitHubIntegrationOut } from "@moloko/shared-types";

/** Where «Войти через GitHub» stands, from what the backend says. */
export type GitHubLoginPhase = "setup" | "ready" | "waiting" | "ended" | "connected";

export function githubLoginPhase(data: GitHubIntegrationOut | undefined): GitHubLoginPhase {
  if (data?.connected) return "connected";
  if (data?.device?.status === "pending") return "waiting";
  if (data?.device) return "ended";
  return data?.oauth_client_id ? "ready" : "setup";
}

export function parseRepos(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[\s,]+/)
        .map((r) => r.trim())
        .filter(Boolean),
    ),
  ];
}

/** The allow-list to save: [] means every repository the account can reach; null = nothing
 * chosen yet (unticking «Все мои репозитории» needs at least one repository). */
export function reposToSave(all: boolean, text: string): string[] | null {
  if (all) return [];
  const repos = parseRepos(text);
  return repos.length ? repos : null;
}
