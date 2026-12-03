import type { ObservationOut, SleepJournalOut, SleepRunOut } from "@moloko/shared-types";

import { api } from "./client";

/** The nightly memory tidy-up: its journal with undo, and the patterns it proposed. */
export const sleepKeys = { all: ["memory-sleep"] as const };

export const getSleepJournal = (signal?: AbortSignal) =>
  api.request<SleepJournalOut>("/memory-sleep?limit=7", { signal });

export const sleepItemAction = (runId: string, itemId: string, action: "undo" | "accept" | "reject") =>
  api.request<SleepRunOut>(`/memory-sleep/runs/${runId}/items/${itemId}/${action}`, { method: "POST" });

export const decideObservation = (id: string, accept: boolean) =>
  api.request<ObservationOut>(`/observations/${id}/${accept ? "accept" : "reject"}`, { method: "POST" });
