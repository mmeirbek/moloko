"use client";

import { useQuery } from "@tanstack/react-query";

import { listPickerModels, modelKeys } from "@/lib/api/chat";

/**
 * The models the owner can chat with, and the one answer to "is any AI model connected?" for
 * every screen (the chat's notice, the first steps). The backend decides it: GET /models also
 * connects a subscription signed in on the server (Claude Code, Codex), #128.
 */
export function usePickerModels() {
  const models = useQuery({ queryKey: modelKeys.picker, queryFn: ({ signal }) => listPickerModels(signal) });
  return { models, noModels: models.data !== undefined && models.data.length === 0 };
}
