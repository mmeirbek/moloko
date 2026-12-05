import type { GitHubIntegrationOut } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { githubLoginPhase, reposToSave } from "./github-state";

const base: GitHubIntegrationOut = {
  connected: false,
  enabled: true,
  token_hint: null,
  login: null,
  allowed_repos: [],
  status: "unknown",
  last_error: null,
  last_checked_at: null,
};
const device = (status: "pending" | "denied" | "expired" | "error") => ({
  status,
  user_code: "WDJB-MJHT",
  verification_uri: "https://github.com/login/device",
  expires_at: "2026-12-05T12:15:00Z",
});

describe("«Войти через GitHub» phases", () => {
  it("asks for the OAuth App's Client ID first", () => {
    expect(githubLoginPhase(undefined)).toBe("setup");
    expect(githubLoginPhase(base)).toBe("setup");
  });

  it("offers the button once a Client ID is set, from Settings or the environment", () => {
    expect(githubLoginPhase({ ...base, oauth_client_id: "Ov23li", oauth_client_id_source: "saved" })).toBe("ready");
    expect(githubLoginPhase({ ...base, oauth_client_id: "Ov23li", oauth_client_id_source: "env" })).toBe("ready");
  });

  it("shows the code while GitHub waits, and a way back when it ends", () => {
    const ready = { ...base, oauth_client_id: "Ov23li" };
    expect(githubLoginPhase({ ...ready, device: device("pending") })).toBe("waiting");
    for (const end of ["denied", "expired", "error"] as const)
      expect(githubLoginPhase({ ...ready, device: device(end) })).toBe("ended");
  });

  it("is connected whichever way the token came", () => {
    expect(githubLoginPhase({ ...base, connected: true, auth_method: "oauth" })).toBe("connected");
    expect(githubLoginPhase({ ...base, connected: true, auth_method: "token" })).toBe("connected");
  });
});

describe("repository allow-list", () => {
  it("«Все мои репозитории» saves an empty list (every repository)", () => {
    expect(reposToSave(true, "me/app")).toEqual([]);
  });

  it("needs at least one repository when the box is unticked", () => {
    expect(reposToSave(false, "  \n ")).toBeNull();
    expect(reposToSave(false, "me/app, me/app\nme/site")).toEqual(["me/app", "me/site"]);
  });
});
