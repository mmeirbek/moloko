"use client";

import type { ProviderOut } from "@moloko/shared-types";

import { claudeCodeStatus, codexStatus, providerKeys } from "@/lib/api/providers";

import { CliSignInCard, type CliSignIn } from "./cli-sign-in-card";

/** Codex with the owner's ChatGPT sign-in (owner's decision 2026-11-04). */
const CODEX: CliSignIn = {
  kind: "codex",
  providerName: "Codex (ChatGPT)",
  namespace: "codex",
  queryKey: providerKeys.codex,
  status: codexStatus,
  modeLabel: (mode) => (mode === "chatgpt" ? "ChatGPT" : (mode ?? "")),
  testId: "codex-card",
};

/** Claude Code with the owner's own Claude subscription (owner's decision 2026-12-02). */
const CLAUDE_CODE: CliSignIn = {
  kind: "claude_code",
  providerName: "Claude Code",
  namespace: "claudeCode",
  queryKey: providerKeys.claudeCode,
  status: claudeCodeStatus,
  modeLabel: (mode, t) => (mode === "subscription" ? t("subscription") : (mode ?? "")),
  testId: "claude-code-card",
};

export function CodexCard({ providers }: { providers: ProviderOut[] | undefined }) {
  return <CliSignInCard cli={CODEX} providers={providers} />;
}

export function ClaudeCodeCard({ providers }: { providers: ProviderOut[] | undefined }) {
  return <CliSignInCard cli={CLAUDE_CODE} providers={providers} />;
}
