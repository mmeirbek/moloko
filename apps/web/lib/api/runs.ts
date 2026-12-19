import type { RunTree, StartedRun } from "@moloko/shared-types";

import { api } from "./client";

// Under the "tasks" prefix so task/agent events refresh them too.
export const runKeys = {
  tree: (id: string) => ["tasks", "runs", id] as const,
};

export const getRunTree = (id: string, signal?: AbortSignal) => api.request<RunTree>(`/runs/${id}`, { signal });
/** The message (and the files uploaded for it) goes to the agents in this chat: Claude Code (or
 *  Codex when only it is connected), or `agentId` («@Codex …»); the photos go to its model too. */
export const handOff = (chatId: string, content: string, attachmentIds: string[] = [], agentId?: string) =>
  api.request<StartedRun>(`/chats/${chatId}/handoff`, {
    method: "POST",
    body: { content, attachment_ids: attachmentIds, ...(agentId ? { agent_id: agentId } : {}) },
  });
