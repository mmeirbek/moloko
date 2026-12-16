"use client";

import type { MemoryOpOut, MessageOut, MessagePage } from "@moloko/shared-types";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { taskKeys } from "@/lib/api/agents";
import { attachStream, cancelMessage, chatKeys, listMessages, sendMessage, speakFirst as postSpeakFirst, type StreamHandlers } from "@/lib/api/chat";

import { deltaBatch } from "./delta-batch";
import { withOp } from "./memory-ops";
import { streamEnd } from "./stream-end";

type Patch = (messages: MessageOut[]) => MessageOut[];

/** `handlers` that also report when the answer's final message (or its hand-off) arrived. */
function noticeEnd(handlers: StreamHandlers, ended: () => void): StreamHandlers {
  return {
    ...handlers,
    onFinished: (message) => {
      ended();
      handlers.onFinished?.(message);
    },
    onHandedOff: (handoff) => {
      ended();
      handlers.onHandedOff?.(handoff);
    },
  };
}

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

  /** Handlers for one stream of an answer; `stop()` when it ends (its waiting tokens go). */
  const handlers = useCallback(
    (assistantId: () => string | null): StreamHandlers & { stop: () => void } => {
      const tokens = deltaBatch((text) =>
        patch((ms) => ms.map((m) => (m.id === assistantId() ? { ...m, content: m.content + text } : m))),
      );
      return {
        stop: tokens.drop,
        onSnapshot: (text: string) => {
          tokens.drop();
          patch((ms) => ms.map((m) => (m.id === assistantId() ? { ...m, content: text } : m)));
        },
        onDelta: tokens.push,
        onMemoryOp: (op: MemoryOpOut) =>
          patch((ms) => ms.map((m) => (m.id === assistantId() ? withOp(m, op) : m))),
        onFinished: (message: MessageOut) => {
          tokens.drop();
          patch((ms) => ms.map((m) => (m.id === message.id ? message : m)));
          void queryClient.invalidateQueries({ queryKey: chatKeys.list });
        },
        // Work for the agents: the chat's answer goes away, the question links to their run.
        onHandedOff: ({ message_id, run_id }: { message_id: string; run_id: string | null }) => {
          tokens.drop();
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
      };
    },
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

  /** Our stream of a running answer broke: reload the thread; the effect below re-attaches. */
  const detach = useCallback(
    (id: string) => {
      if (attached.current === id) attached.current = null;
      void queryClient.invalidateQueries({ queryKey: key });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [queryClient, chatId],
  );

  // Re-attach to an answer that is still being generated (also after our own stream broke:
  // it runs again when the reloaded page arrives).
  const items = query.data?.items;
  const running = items?.find((m) => m.role === "assistant" && m.status === "streaming");
  useEffect(() => {
    if (!running || attached.current === running.id) return;
    attached.current = running.id;
    const controller = new AbortController();
    controllers.current.add(controller);
    const id = running.id;
    let open = true;
    const answer = handlers(() => id);
    attachStream(chatId, id, noticeEnd(answer, () => (open = false)), controller.signal)
      .then(() => null, (error: unknown) => error)
      .then((error) => {
        answer.stop();
        if (streamEnd(error, true, open) === "dropped") detach(id);
      })
      .finally(() => controllers.current.delete(controller));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running?.id, chatId, query.dataUpdatedAt]);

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
      let open = false;
      let failure: unknown = null;
      const controller = new AbortController();
      controllers.current.add(controller);
      const answer = handlers(() => assistantId);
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
              open = true;
              attached.current = assistant.id; // we are already streaming it
              patch((ms) => [...ms, user, assistant]);
            },
            ...noticeEnd(answer, () => (open = false)),
            onEmotion: voice?.onEmotion,
          },
          controller.signal,
        );
      } catch (error) {
        failure = error;
      } finally {
        answer.stop();
        controllers.current.delete(controller);
      }
      const end = streamEnd(failure, accepted, open);
      if (end === "rejected") {
        setSendError(failure);
        void queryClient.invalidateQueries({ queryKey: key });
      } else if (end === "dropped" && assistantId) {
        detach(assistantId);
      } else if (failure && end !== "aborted") {
        void queryClient.invalidateQueries({ queryKey: key });
      }
      return accepted;
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [chatId, handlers, patch, queryClient, detach],
  );

  /** Voice mode: moloko speaks first; false when the server did not start it (busy, no model). */
  const speakFirst = useCallback(
    async (kind: "greet" | "nudge", modelConfigId: string | null, voice: VoiceHooks): Promise<boolean> => {
      let assistantId: string | null = null;
      let accepted = false;
      let open = false;
      let failure: unknown = null;
      const controller = new AbortController();
      controllers.current.add(controller);
      const answer = handlers(() => assistantId);
      try {
        await postSpeakFirst(
          chatId,
          { kind, model_config_id: modelConfigId, ...(voice.onEmotion && { emotion_tags: true }) },
          {
            onInitiated: (assistant) => {
              accepted = true;
              voice.onAccepted?.(null, assistant);
              assistantId = assistant.id;
              open = true;
              attached.current = assistant.id;
              patch((ms) => [...ms, assistant]);
            },
            ...noticeEnd(answer, () => (open = false)),
            onEmotion: voice.onEmotion,
          },
          controller.signal,
        );
      } catch (error) {
        failure = error;
      } finally {
        answer.stop();
        controllers.current.delete(controller);
      }
      const end = streamEnd(failure, accepted, open);
      // Not shown as an error: moloko simply stays quiet (it may be answering elsewhere).
      if (end === "rejected") console.info("voice mode: moloko did not speak first", failure);
      if (end === "dropped" && assistantId) detach(assistantId);
      return accepted;
    },
    [chatId, handlers, patch, detach],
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
