import type { ClaudeCodeStatusOut } from "@moloko/shared-types";

type State = ClaudeCodeStatusOut["state"];

export interface ClaudeCodeView {
  /** Message key under settings.claudeCode.state.* */
  label: State;
  tone: "ok" | "muted" | "bad";
  /** The sign-in steps (the server command) are shown. */
  showSteps: boolean;
  /** «Подключить» (add the plan's models as a provider) can be pressed. */
  canConnect: boolean;
  /** «Проверить» and «Выйти» make sense: the service answers. */
  canCheck: boolean;
  canLogout: boolean;
}

/** What the Claude Code card shows for the service's state; the backend decides the state. */
export function claudeCodeView(state: State): ClaudeCodeView {
  const reachable = state !== "off" && state !== "unreachable";
  const signedIn = state === "signed_in";
  return {
    label: state,
    tone: signedIn ? "ok" : state === "expired" || state === "error" || state === "unreachable" ? "bad" : "muted",
    showSteps: state === "not_signed_in" || state === "expired",
    canConnect: signedIn,
    canCheck: reachable && state !== "not_signed_in",
    canLogout: reachable && state !== "not_signed_in",
  };
}
