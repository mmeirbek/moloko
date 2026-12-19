"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocale } from "next-intl";

import { agentKeys, createAgentFromTemplate, restoreAgent } from "@/lib/api/agents";

/**
 * A new agent from a template (`key` is a built-in key or an own template's id, as
 * `GET /agents/templates` lists them), or an agent removed earlier, brought back.
 */
export type AgentSource = { kind: "template"; key: string } | { kind: "archived"; id: string };

/** Adds the agent. The server decides; the lists show the agent when the event arrives. */
export function useAddAgent(onAdded?: (agentId: string) => void) {
  const locale = useLocale();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (item: AgentSource) =>
      item.kind === "template" ? createAgentFromTemplate({ template: item.key, locale }) : restoreAgent(item.id),
    onSuccess: (agent) => {
      void queryClient.invalidateQueries({ queryKey: agentKeys.all });
      onAdded?.(agent.id);
    },
  });
}
