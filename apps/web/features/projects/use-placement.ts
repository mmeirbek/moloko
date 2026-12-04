"use client";

import type { PlacementUpdate } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { chatKeys } from "@/lib/api/chat";
import { taskKeys } from "@/lib/api/agents";
import { placeItem, projectKeys } from "@/lib/api/projects";

export type ItemRef = { kind: "chat" | "task"; id: string };

/** Star a chat or task, or move it to a project; the lists and the project counts refresh. */
export function usePlacement() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ item, change }: { item: ItemRef; change: PlacementUpdate }) => placeItem(item.kind, item.id, change),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      void queryClient.invalidateQueries({ queryKey: projectKeys.all });
    },
  });
}
