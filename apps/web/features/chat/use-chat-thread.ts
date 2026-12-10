"use client";

import type { MemoryOpOut, MessageOut, MessagePage } from "@moloko/shared-types";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { taskKeys } from "@/lib/api/agents";
import { attachStream, cancelMessage, chatKeys, listMessages, sendMessage, speakFirst as postSpeakFirst } from "@/lib/api/chat";

import { withOp } from "./memory-ops";

type Patch = (messages: MessageOut[]) => MessageOut[];

/** What voice mode wants to know about a message it sends. */
export type VoiceHooks = {
  /** `user` is null when moloko spoke first. */
  onAccepted?: (user: MessageOut | null, assistant: MessageOut | null) => void;
  onEmotion?: (mark: { at: number; emotion: string }) => void;
};

/**
 * Messages of one conversation plus live streaming. The server owns the state:
 * this hook only mirrors it (initial page, SSE deltas, final saved message), and
 * re-attaches to an answer that is still running (reload, another device).
 */
export function useChatThread(chatId: string) {
  const queryClient = useQueryClient();
  const key = chatKeys.messages(chatId);
  // An empty id = no chat yet (the desktop /quick page before its first question).
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => listMessages(chatId, signal), enabled: chatId !== "" });
  const [sendError, setSendError] = useState<unknown>(null);
  const attached = useRef<string | null>(null);
  const controllers = useRef(new Set<AbortController>());

  const patch = useCallback(
    (fn: Patch) => {
      queryClient.setQueryData<MessagePage>(key, (page) =>
        page ? { ...page, items: fn(page.items) } : page,
      );
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [queryClient, chatId],
  );

  const handlers = useCallback(
    (assistantId: () => string | null) => ({
      onSnapshot: (text: string) =>
        patch((ms) => ms.map((m) => (m.id === assistantId() ? { ...m, content: text } : m))),
      onDelta: (text: string) =>
        patch((ms) =>
          ms.map((m) => (m.id === assistantId() ? { ...m, content: m.content + text } : m)),
        ),
      onMemoryOp: (op: MemoryOpOut) =>
        patch((ms) => ms.map((m) => (m.id === assistantId() ? withOp(m, op) : m))),
      onFinished: (message: MessageOut) => {
        patch((ms) => ms.map((m) => (m.id === message.id ? message : m)));
        void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      },
      // Work for the agents: the chat's answer goes away, the question links to their run.
      onHandedOff: ({ message_id, run_id }: { message_id: string; run_id: string | null }) => {
        patch((ms) => {
          const at = ms.findIndex((m) => m.id === message_id);
          const question = [...ms.slice(0, Math.max(at, 0))].reverse().find((m) => m.role === "user");
          return ms
            .filter((m) => m.id !== message_id)
            .map((m) => (m.id === question?.id && run_id ? { ...m, agent_run_id: run_id } : m));
        });
        void queryClient.invalidateQueries({ queryKey: chatKeys.messages(chatId) });
        void queryClient.invalidateQueries({ queryKey: chatKeys.list });
        void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      },
    }),
    [patch, queryClient, chatId],
  );

  // Abort open streams when leaving the page (the server keeps generating).
  useEffect(() => {
    const open = controllers.current;
    return () => {
      for (const c of open) c.abort();
      open.clear();
    };
  }, [chatId]);

  // Re-attach to an answer that is still being generated.
  const items = query.data?.items;
  const running = items?.find((m) => m.role === "assistant" && m.status === "streaming");
  useEffect(() => {
    if (!running || attached.current === running.id) return;
    attached.current = running.id;
    const controller = new AbortController();
    controllers.current.add(controller);
    const id = running.id;
    attachStream(chatId, id, handlers(() => id), controller.signal)
      .catch(() => void queryClient.invalidateQueries({ queryKey: key }))
      .finally(() => controllers.current.delete(controller));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running?.id, chatId]);

  /**
   * Resolves to false when the server never accepted the message (the caller restores the draft).
   * `voice` (voice mode): `onAccepted` tells which messages the server created (it follows its
   * answer); with `onEmotion` the answer marks its feeling (issue #104).
   */
  const send = useCallback(
    async (
      content: string,
      modelConfigId: string | null,
      attachmentIds: string[] = [],
      voice?: VoiceHooks,
    ): Promise<boolean> => {
      setSendError(null);
      let assistantId: string | null = null;
      let accepted = false;
      const controller = new AbortController();
      controllers.current.add(controller);
      try {
        await sendMessage(
          chatId,
          {
            content,
            model_config_id: modelConfigId,
            attachment_ids: attachmentIds,
            ...(voice && { voice: true }),
            ...(voice?.onEmotion && { emotion_tags: true }),
          },
          {
            onCreated: (user, assistant) => {
              accepted = true;
              voice?.onAccepted?.(user, assistant);
              if (!assistant) {
                // In line behind the answer being written: answered right after, and that
                // answer is re-attached to like one started on another device.
                patch((ms) => [...ms, user]);
                return;
              }
              assistantId = assistant.id;
              attached.current = assistant.id; // we are already streaming it
              patch((ms) => [...ms, user, assistant]);
            },
            ...handlers(() => assistantId),
            onEmotion: voice?.onEmotion,
          },
          controller.signal,
        );
      } catch (error) {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          setSendError(error);
          void queryClient.invalidateQueries({ queryKey: key });
        }
      } finally {
        controllers.current.delete(controller);
      }
      return accepted;
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [chatId, handlers, patch, queryClient],
  );

  /** Voice mode: moloko speaks first; false when the server did not start it (busy, no model). */
  const speakFirst = useCallback(
    async (kind: "greet" | "nudge", modelConfigId: string | null, voice: VoiceHooks): Promise<boolean> => {
      let assistantId: string | null = null;
      let accepted = false;
      const controller = new AbortController();
      controllers.current.add(controller);
      try {
        await postSpeakFirst(
          chatId,
          { kind, model_config_id: modelConfigId, ...(voice.onEmotion && { emotion_tags: true }) },
          {
            onInitiated: (assistant) => {
              accepted = true;
              voice.onAccepted?.(null, assistant);
              assistantId = assistant.id;
              attached.current = assistant.id;
              patch((ms) => [...ms, assistant]);
            },
            ...handlers(() => assistantId),
            onEmotion: voice.onEmotion,
          },
          controller.signal,
        );
      } catch (error) {
        // Not shown as an error: moloko simply stays quiet (it may be answering elsewhere).
        if (!(error instanceof DOMException && error.name === "AbortError")) console.info("voice mode: moloko did not speak first", error);
      } finally {
        controllers.current.delete(controller);
      }
      return accepted;
    },
    [chatId, handlers, patch],
  );

  const cancel = useCallback(async () => {
    if (!running) return;
    try {
      await cancelMessage(chatId, running.id);
    } catch (error) {
      setSendError(error);
    }
  }, [chatId, running]);

  return {
    messages: items ?? [],
    isLoading: query.isPending,
    loadError: query.error,
    reload: () => void query.refetch(),
    isRunning: Boolean(running),
    sendError,
    clearSendError: () => setSendError(null),
    send,
    speakFirst,
    cancel,
  };
}
