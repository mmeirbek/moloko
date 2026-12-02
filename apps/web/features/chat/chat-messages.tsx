"use client";

/** One message of a chat: the owner's bubble, moloko's answer, and their shared context. */
import { ActionBarPrimitive, MessagePrimitive, useAui, useAuiState, type ThreadMessageLike } from "@assistant-ui/react";
import type { MessageOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { createContext, useContext, useEffect, useSyncExternalStore } from "react";

import { LogoMark } from "@/components/brand/logo";
import { Check, Clock, Copy, Network, RotateCcw, Square, Volume2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Thinking } from "@/components/ui/thinking";
import { readAloud, speakingNow, stopSpeaking, subscribeSpeaking } from "@/features/voice/read-aloud";

import { AttachmentChip } from "./attachment-chip";
import { RecalledSources } from "./chat-memory";
import { MarkdownText } from "./markdown";

/** Our own message records, so message components can show server-side details. */
export const MessagesById = createContext<Map<string, MessageOut>>(new Map());
export const RetryContext = createContext<(messageId: string) => void>(() => {});

export function toThreadMessage(m: MessageOut): ThreadMessageLike {
  const base = {
    id: m.id,
    role: m.role === "user" ? ("user" as const) : ("assistant" as const),
    content: [{ type: "text" as const, text: m.content }],
    createdAt: new Date(m.created_at),
  };
  if (m.role === "user") return base;
  const status: ThreadMessageLike["status"] =
    m.status === "streaming"
      ? { type: "running" }
      : m.status === "completed"
        ? { type: "complete", reason: "stop" }
        : m.status === "cancelled"
          ? { type: "incomplete", reason: "cancelled" }
          : { type: "incomplete", reason: "error", error: m.error_message ?? "error" };
  return { ...base, status };
}

function useCurrentMessage(): MessageOut | undefined {
  const id = useAuiState((s) => s.message.id);
  return useContext(MessagesById).get(id);
}

export const AnsweredRuns = createContext<Set<string>>(new Set());

export function UserMessage() {
  const t = useTranslations("chat");
  const message = useCurrentMessage();
  const answered = useContext(AnsweredRuns);
  const runId = message?.agent_run_id;
  return (
    <MessagePrimitive.Root className="flex flex-col items-end gap-1.5">
      <div className="max-w-[85%] rounded-2xl bg-muted px-4 py-2.5 whitespace-pre-wrap text-foreground">
        <MessagePrimitive.Parts />
      </div>
      {message?.attachments && message.attachments.length > 0 && (
        <ul className="flex max-w-[85%] flex-wrap justify-end gap-1" aria-label={t("attachments")}>
          {message.attachments.map((a) => (
            <AttachmentChip key={a.id} chatId={message.conversation_id} attachment={a} />
          ))}
        </ul>
      )}
      {message?.status === "queued" && (
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground" data-testid="message-queued">
          <Clock className="size-3.5" aria-hidden /> {t("queued")}
        </span>
      )}
      {runId && (
        <Link
          href={`/runs/${runId}`}
          className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:underline"
        >
          <Network className="size-3.5" />
          {answered.has(runId) ? t("handedOff") : <Thinking label={t("agentsWorking")} since={message?.created_at} className="text-xs" testId="agents-working" />}
        </Link>
      )}
    </MessagePrimitive.Root>
  );
}

/** Read an answer aloud (Sprint 15): the server's voice, else the device's own. */
function ReadAloudButton({ id, text }: { id: string; text: string }) {
  const t = useTranslations("chat");
  const speaking = useSyncExternalStore(subscribeSpeaking, speakingNow, () => null) === id;
  return (
    <Button
      variant="ghost"
      size="icon"
      className="size-8 text-muted-foreground"
      aria-label={speaking ? t("stopReading") : t("readAloud")}
      title={speaking ? t("stopReading") : t("readAloud")}
      aria-pressed={speaking}
      onClick={() => (speaking ? stopSpeaking() : void readAloud(id, text).catch(() => undefined))}
      data-testid="read-aloud"
    >
      {speaking ? <Square /> : <Volume2 />}
    </Button>
  );
}

export function AssistantMessage() {
  const t = useTranslations("chat");
  const tc = useTranslations("common");
  const message = useCurrentMessage();
  const retry = useContext(RetryContext);
  const failed = message?.status === "failed";
  const cancelled = message?.status === "cancelled";
  const streaming = message?.status === "streaming";
  const errorText = (m: MessageOut) => {
    const key = `errors.${m.error_code}` as Parameters<typeof t>[0];
    return t.has(key) ? t(key) : m.error_message;
  };

  return (
    <MessagePrimitive.Root className="flex gap-3">
      {/* moloko's own face on its answers: the logo tile. */}
      <LogoMark size="sm" className="mt-0.5" />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="max-w-full text-sm leading-relaxed">
          {streaming && !message?.content ? (
            <Thinking phases={[t("thinking"), t("pondering"), t("composing"), t("stillThinking")]} since={message?.created_at} className="py-1.5 text-muted-foreground" />
          ) : (
            <MessagePrimitive.Parts components={{ Text: MarkdownText }} />
          )}
        </div>
        {streaming && !!message?.content && <Thinking label={t("writing")} className="text-xs text-muted-foreground" />}
        {failed && message && (
          <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
            <p>{errorText(message)}</p>
            <div className="mt-1 flex items-center justify-between gap-2">
              {message.error_id && (
                <span className="font-mono text-xs text-muted-foreground">{tc("errorId", { id: message.error_id })}</span>
              )}
              <Button size="sm" variant="outline" onClick={() => retry(message.id)}>
                <RotateCcw /> {tc("retry")}
              </Button>
            </div>
          </div>
        )}
        {cancelled && <p className="text-xs text-muted-foreground">{t("stopped")}</p>}
        {message?.status === "completed" && (
          <ActionBarPrimitive.Root className="-ml-2 flex items-center gap-1 text-xs text-muted-foreground">
            <ActionBarPrimitive.Copy asChild>
              <Button variant="ghost" size="icon" className="size-8 text-muted-foreground" aria-label={t("copy")} title={t("copy")}>
                <Copy className="[[data-copied]_&]:hidden" />
                <Check className="hidden [[data-copied]_&]:block" />
              </Button>
            </ActionBarPrimitive.Copy>
            <ReadAloudButton id={message.id} text={message.content} />
            {message.model && (
              <span className="font-mono">
                {message.model}
                {message.output_tokens != null && ` · ${t("tokens", { count: message.output_tokens })}`}
              </span>
            )}
          </ActionBarPrimitive.Root>
        )}
        {message && !failed && message.recalled_sources && <RecalledSources sources={message.recalled_sources} />}
      </div>
    </MessagePrimitive.Root>
  );
}

/** Puts a draft back into the composer (a message the server did not accept is not lost). */
export function DraftRestorer({ draft, onRestored }: { draft: string | null; onRestored: () => void }) {
  const aui = useAui();
  useEffect(() => {
    if (draft === null) return;
    const composer = aui.composer();
    if (!composer.getState().text) composer.setText(draft);
    onRestored();
  }, [aui, draft, onRestored]);
  return null;
}

