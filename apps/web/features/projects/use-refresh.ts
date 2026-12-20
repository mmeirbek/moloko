"use client";

import { useQueryClient } from "@tanstack/react-query";

import { taskKeys } from "@/lib/api/agents";
import { chatKeys } from "@/lib/api/chat";
import { projectKeys } from "@/lib/api/projects";

/** A project changed: its list, the chats' and the tasks' (their project chips and counts). */
export function useRefreshProjects() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: projectKeys.all });
    void queryClient.invalidateQueries({ queryKey: chatKeys.list });
    void queryClient.invalidateQueries({ queryKey: taskKeys.all });
  };
}
