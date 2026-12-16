"use client";

import type { EventEnvelope, MessagePage } from "@moloko/shared-types";
import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { chatKeys } from "@/lib/api/chat";

import { staleFilter, stalePrefix, type StaleFilter } from "./invalidation";
import { RealtimeClient, type SnapshotSignal } from "./socket";
import { useRealtimeStore } from "./store";

const ClientContext = createContext<RealtimeClient | null>(null);

export function useRealtimeClient() {
  return useContext(ClientContext);
}

/** Keeps the WebSocket open while the app is shown and turns events into cache updates. */
export function RealtimeProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [client] = useState(
    () =>
      new RealtimeClient({
        onUnauthenticated: () => {
          // Back to this page after signing in (the desktop window must return to /quick).
          const next = encodeURIComponent(window.location.pathname);
          window.location.assign(`/login?next=${next}`); // eslint-disable-line @next/next/no-location-assign-relative-destination
        },
      }),
  );

  useEffect(() => {
    // A busy run sends an event per step and a chat answer one per token: refetch at most once
    // per burst, and never abort a refetch that is already on its way.
    const due: StaleFilter[] = [];
    let timer: ReturnType<typeof setTimeout> | null = null;
    const refresh = (stale: StaleFilter) => {
      due.push(stale);
      timer ??= setTimeout(() => {
        timer = null;
        const filters = due.splice(0);
        void queryClient.invalidateQueries(
          { predicate: (query) => filters.some((stale) => stale(query.queryKey)) },
          { cancelRefetch: false },
        );
      }, 250);
    };

    const off = client.subscribe((event: EventEnvelope | SnapshotSignal) => {
      if (event.type === "snapshot") {
        // Caught up after a gap too long to replay: refresh everything that may be stale. The
        // first snapshot replaces nothing (the pages just loaded their data).
        if ((event as SnapshotSignal).resync) void queryClient.invalidateQueries();
        return;
      }
      const e = event as EventEnvelope;
      const stale = staleFilter(e);
      if (stale) refresh(stale);
      if (e.type === "chat.message_started") {
        // Another device started an answer we don't know yet: load it (we then re-attach).
        const conversationId = String(e.payload.conversation_id ?? "");
        const page = queryClient.getQueryData<MessagePage>(chatKeys.messages(conversationId));
        if (page && !page.items.some((m) => m.id === e.payload.message_id)) {
          refresh(stalePrefix(chatKeys.messages(conversationId)));
        }
      }
    });
    client.start();
    const wake = () => client.nudge();
    const onVisibility = () => document.visibilityState === "visible" && wake();
    window.addEventListener("online", wake);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      if (timer) clearTimeout(timer);
      off();
      client.stop();
      useRealtimeStore.getState().reset();
      window.removeEventListener("online", wake);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [client, queryClient]);

  return <ClientContext.Provider value={client}>{children}</ClientContext.Provider>;
}

export function ConnectionDot({ className }: { className?: string }) {
  const status = useRealtimeStore((s) => s.status);
  const color = status === "online" ? "bg-grass" : status === "connecting" ? "bg-amber-400" : "bg-destructive";
  return <span aria-hidden="true" className={`inline-block size-2 rounded-full ${color} ${className ?? ""}`} />;
}
