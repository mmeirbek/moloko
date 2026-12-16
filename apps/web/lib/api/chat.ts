import type {
  AttachmentOut,
  CancelResult,
  ConversationCreate,
  ConversationOut,
  ConversationPage,
  ConversationSummaryOut,
  ConversationUpdate,
  MemoryOpOut,
  MessageOut,
  MessagePage,
  ModelOut,
} from "@moloko/shared-types";

import { api, type UploadOptions } from "./client";
import { API_BASE } from "./config";
import { readSse } from "./sse";

export const chatKeys = {
  list: ["chats"] as const,
  detail: (id: string) => ["chats", id] as const,
  messages: (id: string) => ["chats", id, "messages"] as const,
  summary: (id: string) => ["chats", id, "summary"] as const,
};
export const modelKeys = { picker: ["models", "enabled"] as const };

export function listChats(signal?: AbortSignal): Promise<ConversationPage> {
  return api.request<ConversationPage>("/chats?limit=100", { signal });
}

export function createChat(body: ConversationCreate = {}): Promise<ConversationOut> {
  return api.request<ConversationOut>("/chats", { method: "POST", body });
}

export function getChat(id: string, signal?: AbortSignal): Promise<ConversationOut> {
  return api.request<ConversationOut>(`/chats/${id}`, { signal });
}

/** The rolling summary of the chat's older messages — what the model remembers of them. */
export function getChatSummary(id: string, signal?: AbortSignal): Promise<ConversationSummaryOut> {
  return api.request<ConversationSummaryOut>(`/chats/${id}/summary`, { signal });
}

export function updateChat(id: string, body: ConversationUpdate): Promise<ConversationOut> {
  return api.request<ConversationOut>(`/chats/${id}`, { method: "PATCH", body });
}

export function deleteChat(id: string): Promise<void> {
  return api.request<void>(`/chats/${id}`, { method: "DELETE" });
}

export function listMessages(id: string, signal?: AbortSignal): Promise<MessagePage> {
  return api.request<MessagePage>(`/chats/${id}/messages?limit=200`, { signal });
}

export function cancelMessage(chatId: string, messageId: string): Promise<CancelResult> {
  return api.request<CancelResult>(`/chats/${chatId}/messages/${messageId}/cancel`, {
    method: "POST",
  });
}

export function listPickerModels(signal?: AbortSignal): Promise<ModelOut[]> {
  return api.request<ModelOut[]>("/models", { signal });
}

export type StreamHandlers = {
  /** `assistant` is null for a message sent while an answer is still being written: it waits
   * in line and is answered right after (the answer then streams like one from another device). */
  onCreated?: (user: MessageOut, assistant: MessageOut | null) => void;
  /** Voice mode: moloko speaks first — its message, no question before it. */
  onInitiated?: (assistant: MessageOut) => void;
  onSnapshot?: (text: string) => void;
  onDelta?: (text: string) => void;
  onFinished?: (message: MessageOut) => void;
  /** The answer searched or changed memory (a chip in the thread; also saved on the answer). */
  onMemoryOp?: (op: MemoryOpOut) => void;
  /** The chat gave the message to the agents (its answer is removed; theirs comes later). */
  /** `run_id` is null while the task waits in line for the Orchestrator (linked once it starts). */
  onHandedOff?: (handoff: { message_id: string; task_id: string; run_id: string | null }) => void;
  /** Voice mode (issue #104): the feeling of the answer from offset `at` (the server strips the tags). */
  onEmotion?: (mark: { at: number; emotion: string }) => void;
};

/** The chat's streams send a heartbeat every 15 s (app/api/sse.py); silence this long = a dead link. */
const CHAT_STREAM_IDLE_MS = 40_000;

async function consume(response: Response, handlers: StreamHandlers): Promise<void> {
  if (!response.body) return;
  for await (const { event, data } of readSse(response.body, { idleMs: CHAT_STREAM_IDLE_MS })) {
    const d = data as Record<string, unknown>;
    if (event === "message.created" && !d.user_message) {
      handlers.onInitiated?.(d.assistant_message as MessageOut);
    } else if (event === "message.created") {
      handlers.onCreated?.(d.user_message as MessageOut, (d.assistant_message as MessageOut | null) ?? null);
    } else if (event === "message.snapshot") {
      handlers.onSnapshot?.(String(d.text ?? ""));
    } else if (event === "message.delta") {
      handlers.onDelta?.(String(d.text ?? ""));
    } else if (event === "message.completed" || event === "message.failed") {
      handlers.onFinished?.(d.message as MessageOut);
    } else if (event === "message.memory_op") {
      handlers.onMemoryOp?.(d as unknown as MemoryOpOut);
    } else if (event === "message.emotion") {
      handlers.onEmotion?.({ at: Number(d.at) || 0, emotion: String(d.emotion ?? "") });
    } else if (event === "message.handed_off") {
      handlers.onHandedOff?.({ message_id: String(d.message_id), task_id: String(d.task_id), run_id: d.run_id ? String(d.run_id) : null });
    }
  }
}

/** Send a message and stream the answer. The answer is saved server-side even if this aborts. */
export async function sendMessage(
  chatId: string,
  body: {
    content: string;
    model_config_id?: string | null;
    attachment_ids?: string[];
    emotion_tags?: boolean;
    /** Voice mode: a spoken answer (short, from the voice model; the chat's model stays). */
    voice?: boolean;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await api.stream(`/chats/${chatId}/messages`, { method: "POST", body, signal });
  await consume(response, handlers);
}

/** Voice mode: moloko speaks first (a greeting or a follow-up after a silence); streams it like an answer. */
export async function speakFirst(
  chatId: string,
  body: { kind: "greet" | "nudge"; model_config_id?: string | null; emotion_tags?: boolean },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await api.stream(`/chats/${chatId}/voice/speak-first`, { method: "POST", body, signal });
  await consume(response, handlers);
}

/** Voice mode opened: the server gets its model ready (Claude Code starts a process ahead). */
export function warmVoice(chatId: string, modelConfigId: string | null): Promise<{ provider_kind: string; model: string; warmed: boolean }> {
  return api.request(`/chats/${chatId}/voice/warm`, { method: "POST", body: { model_config_id: modelConfigId } });
}

/** Re-attach to an answer that is still being generated (e.g. opened on another device). */
export async function attachStream(
  chatId: string,
  messageId: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await api.stream(`/chats/${chatId}/messages/${messageId}/stream`, { signal });
  await consume(response, handlers);
}

/** Where an attached file can be shown or downloaded (same origin; the cookie authorises it). */
export const attachmentUrl = (chatId: string, attachmentId: string) =>
  `${API_BASE}/chats/${chatId}/attachments/${attachmentId}/content`;

/** Upload any file (no type, size or count limit); send its id with the next message. */
export function uploadAttachment(chatId: string, file: File, opts: UploadOptions = {}): Promise<AttachmentOut> {
  const form = new FormData();
  form.append("file", file, file.name);
  return api.upload<AttachmentOut>(`/chats/${chatId}/attachments`, form, opts);
}

/** Voice input: the recording goes to the speech-to-text engine (local model or provider), text comes back. */
export function transcribeAudio(audio: Blob, filename: string, language: string): Promise<{ text: string }> {
  const form = new FormData();
  form.append("audio", audio, filename);
  form.append("language", language);
  return api.request<{ text: string }>("/ai/transcribe", { method: "POST", body: form });
}
