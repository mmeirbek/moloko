"use client";

import { useSyncExternalStore } from "react";

/*
 * When the owner last opened the agents panel on this device: failures after it make the chip
 * red. A view preference of this browser, not agent state — the tasks themselves stay failed on
 * the server and in the task list.
 */
const KEY = "moloko.agents.seenAt";
const listeners = new Set<() => void>();

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

function read(): number {
  const value = Number(window.localStorage.getItem(KEY));
  return Number.isFinite(value) ? value : 0;
}

export function useSeenAt(): number {
  return useSyncExternalStore(subscribe, read, () => 0);
}

export function markSeen(now: number = Date.now()) {
  window.localStorage.setItem(KEY, String(now));
  for (const cb of listeners) cb();
}
