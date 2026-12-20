"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";

import { taskKeys } from "@/lib/api/agents";
import { chatKeys } from "@/lib/api/chat";
import { handOff } from "@/lib/api/runs";
import { useRealtimeStore } from "@/lib/realtime/store";

import { parseAgentMention, type Mention, type MentionAgent } from "./agent-mention";

/** The agents a message can be addressed to: Claude Code and Codex. */
export function useMentionAgents(): MentionAgent[] {
  const agents = useRealtimeStore((s) => s.agents);
  return useMemo(
    () =>
      Object.values(agents)
        .filter((a) => !a.archived_at && (a.runtime === "claude_code" || a.runtime === "codex"))
        .map((a) => ({ id: a.id, name: a.name }))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [agents],
  );
}

/** «@Codex почини…» → that agent works on it right in this chat: the message, its steps under
 *  it and its answer stay here. The files attached to the
 *  message go with it (into the task's folder; photos to its model). */
export function useAgentTask() {
  const agents = useMentionAgents();
  const queryClient = useQueryClient();
  return {
    match: (text: string) => parseAgentMention(text, agents),
    start: async (chatId: string, mention: Mention, attachmentIds: string[] = []) => {
      await handOff(chatId, mention.text, attachmentIds, mention.agent.id);
      await queryClient.invalidateQueries({ queryKey: chatKeys.messages(chatId) });
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
    },
  };
}
