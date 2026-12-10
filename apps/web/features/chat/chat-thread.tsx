"use client";

import {
  ActionBarPrimitive,
  AssistantRuntimeProvider,
  MessagePrimitive,
  ThreadPrimitive,
  useAui,
  useAuiState,
  useExternalStoreRuntime,
  type AppendMessage,
  type ThreadMessageLike,
} from "@assistant-ui/react";
import type { AttachmentOut, MessageOut } from "@moloko/shared-types";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { LogoMark } from "@/components/brand/logo";
import { ArrowDown, Check, Clock, Copy, Network, RotateCcw, Sparkles } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Thinking } from "@/components/ui/thinking";
import { Skeleton } from "@/components/ui/skeleton";
import { disabledProvider, useErrorMessage } from "@/features/auth/use-error-message";
import { useVoiceMode } from "@/features/voice/conversation/use-voice-mode";
import type { VoiceMessage } from "@/features/voice/mic-button";
import { autoReadEnabled, readAloud } from "@/features/voice/read-aloud";
import { chatKeys, getChat, updateChat, uploadAttachment } from "@/lib/api/chat";
import { listPersonas, personaKeys } from "@/lib/api/personas";
import { handOff } from "@/lib/api/runs";
import { useDocumentTitle } from "@/lib/hooks";
import { cn } from "@/lib/utils";

import { RunProcess } from "@/features/tasks/task-process";

import { useAnswerFeedback } from "./answer-feedback";
import { AttachmentChip } from "./attachment-chip";
import { useComposerAttachments } from "./attachments";
import { ChatFrame } from "./chat-frame";
import { SummaryNotice } from "./chat-memory";
import { ChatPanel } from "./chat-panel";
import { citable } from "./memory-used";
import { MemoryUsedPanel } from "./memory-used-panel";
import { ReadAloudButton } from "./read-aloud-button";
import { ChatActions, ChatProject } from "./chat-actions";
import { useChatTitle } from "./chat-title";
import { usePickerModels } from "./use-models";
import { Composer, MenuRow } from "./composer";
import { CitationContext, MarkdownText, type Citations } from "./markdown";
import { ModelPicker, modelLabel } from "./model-picker";
import { PersonaPicker } from "./persona-picker";
import { TurnOnProvider } from "./provider-off";
import { useAgentTask } from "./use-agent-task";
import { useChatThread } from "./use-chat-thread";
import { ChatWelcome } from "./welcome";

/** Our own message records, so message components can show server-side details. */
const MessagesById = createContext<Map<string, MessageOut>>(new Map());
const RetryContext = createContext<(messageId: string) => void>(() => {});

function toThreadMessage(m: MessageOut): ThreadMessageLike {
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

const AnsweredRuns = createContext<Set<string>>(new Set());

function UserMessage() {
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
      {/* The agents' work, on the same timeline as in a task (folded into «N шагов» once done). */}
      {runId && <RunProcess runId={runId} />}
    </MessagePrimitive.Root>
  );
}

/** Under a finished answer: copy, read aloud, 👍/👎 (with its reasons panel), the model. */
function AnswerActions({ message }: { message: MessageOut }) {
  const t = useTranslations("chat");
  const feedback = useAnswerFeedback(message);
  return (
    <>
      <ActionBarPrimitive.Root className="-ml-2 flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
        <ActionBarPrimitive.Copy asChild>
          <Button variant="ghost" size="icon" className="size-8 text-muted-foreground" aria-label={t("copy")} title={t("copy")}>
            <Copy className="[[data-copied]_&]:hidden" />
            <Check className="hidden [[data-copied]_&]:block" />
          </Button>
        </ActionBarPrimitive.Copy>
        <ReadAloudButton id={message.id} text={message.content} />
        {feedback.buttons}
        {message.initiative && <span data-testid="message-initiative">{t("initiative")}</span>}
        {message.model && (
          <span>
            {message.model}
            {message.output_tokens != null && ` · ${t("tokens", { count: message.output_tokens })}`}
          </span>
        )}
      </ActionBarPrimitive.Root>
      {feedback.panel}
    </>
  );
}

function AssistantMessage() {
  const t = useTranslations("chat");
  const tc = useTranslations("common");
  const te = useTranslations("errors");
  const message = useCurrentMessage();
  const retry = useContext(RetryContext);
  const failed = message?.status === "failed";
  const cancelled = message?.status === "cancelled";
  const streaming = message?.status === "streaming";
  const errorText = (m: MessageOut) => {
    const key = `errors.${m.error_code}` as Parameters<typeof t>[0];
    if (t.has(key)) return t(key);
    // Any other backend code: its general text (provider_disabled is in chat.errors above).
    const general = (m.error_code ?? "") as Parameters<typeof te>[0];
    return general && te.has(general) ? te(general) : m.error_message;
  };
  // «Что я использовал»: collapsed until opened, or until a [n] in the text is tapped.
  const [usedOpen, setUsedOpen] = useState(false);
  const [focus, setFocus] = useState<{ n: number; at: number } | null>(null);
  const memoryUsed = message?.memory_used;
  const citations = useMemo<Citations | null>(() => {
    const known = citable(memoryUsed);
    if (known.size === 0) return null;
    return {
      known,
      onCite: (n) => {
        setUsedOpen(true);
        setFocus({ n, at: Date.now() });
      },
      label: (n) => t("used.cite", { n }),
    };
  }, [memoryUsed, t]);

  return (
    <MessagePrimitive.Root className="flex gap-3">
      {/* moloko's own face on its answers: the logo tile. */}
      <LogoMark size="sm" className="mt-0.5" />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="max-w-full text-sm leading-relaxed">
          {streaming && !message?.content ? (
            <Thinking phases={[t("thinking"), t("pondering"), t("composing"), t("stillThinking")]} since={message?.created_at} className="py-1.5 text-muted-foreground" />
          ) : (
            <CitationContext.Provider value={citations}>
              <MessagePrimitive.Parts components={{ Text: MarkdownText }} />
            </CitationContext.Provider>
          )}
        </div>
        {streaming && !!message?.content && <Thinking label={t("writing")} className="text-xs text-muted-foreground" />}
        {failed && message && (
          <div role="alert" className="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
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
        {message?.status === "completed" && <AnswerActions message={message} />}
        {message && !failed && <MemoryUsedPanel message={message} open={usedOpen} onOpenChange={setUsedOpen} focus={focus} />}
      </div>
    </MessagePrimitive.Root>
  );
}

/** Puts a draft back into the composer (a message the server did not accept is not lost). */
function DraftRestorer({ draft, onRestored }: { draft: string | null; onRestored: () => void }) {
  const aui = useAui();
  useEffect(() => {
    if (draft === null) return;
    const composer = aui.composer();
    if (!composer.getState().text) composer.setText(draft);
    onRestored();
  }, [aui, draft, onRestored]);
  return null;
}

export function ChatThread({ chatId }: { chatId: string }) {
  const t = useTranslations("chat");
  const tMemory = useTranslations("memory");
  const tPersonas = useTranslations("personas");
  const personas = useQuery({ queryKey: personaKeys.all, queryFn: ({ signal }) => listPersonas(signal) });
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const thread = useChatThread(chatId);
  // Sprint 15: an answer to a spoken question is read aloud (unless switched off on the device).
  const spokenQuestion = useRef(false);
  const lastAnswer = [...thread.messages].reverse().find((m) => m.role === "assistant");
  useEffect(() => {
    if (!spokenQuestion.current || !lastAnswer || lastAnswer.status !== "completed") return;
    spokenQuestion.current = false;
    if (autoReadEnabled()) void readAloud(lastAnswer.id, lastAnswer.content).catch(() => undefined);
  }, [lastAnswer?.id, lastAnswer?.status]); // eslint-disable-line react-hooks/exhaustive-deps
  const chatTitle = useChatTitle();
  const chat = useQuery({ queryKey: chatKeys.detail(chatId), queryFn: ({ signal }) => getChat(chatId, signal) });
  useDocumentTitle(chat.data ? chatTitle(chat.data.title) : null);
  const { models, noModels } = usePickerModels();
  const [modelOverride, setModelOverride] = useState<string | null | undefined>(undefined);
  const [agentsMode, setAgentsMode] = useState(false);
  const agentTask = useAgentTask();
  const [handoffError, setHandoffError] = useState<unknown>(null);
  const [handingOff, setHandingOff] = useState(false);
  const [modelError, setModelError] = useState<unknown>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const clearDraft = useCallback(() => setDraft(null), []);
  const files = useComposerAttachments({ upload: (file, opts) => uploadAttachment(chatId, file, opts) });
  const selectedModel = modelOverride !== undefined ? modelOverride : (chat.data?.model_config_id ?? null);

  const persona = personas.data?.find((p) => p.id === chat.data?.persona_id);
  const answeringModel = models.data?.find((m) => (selectedModel ? m.id === selectedModel : m.is_default));
  const voiceTitle = [persona && (persona.emoji ? `${persona.emoji} ${persona.name}` : persona.name), answeringModel && modelLabel(answeringModel)]
    .filter(Boolean)
    .join(" · ");
  // Sprint 21: the hands-free voice conversation over this chat (its role and model).
  const voice = useVoiceMode({ chatId, thread, model: selectedModel, title: voiceTitle });

  const byId = useMemo(() => new Map(thread.messages.map((m) => [m.id, m])), [thread.messages]);
  const answeredRuns = useMemo(
    () => new Set(thread.messages.filter((m) => m.role === "assistant" && m.agent_run_id).map((m) => m.agent_run_id!)),
    [thread.messages],
  );
  const lastUser = [...thread.messages].reverse().find((m) => m.role === "user");
  // Spec 14.3: propose handing complex multi-step requests to the agents.
  const looksComplex =
    !!lastUser &&
    !lastUser.agent_run_id &&
    (lastUser.content.length > 400 ||
      lastUser.content.split("\n").filter((l) => /^\s*(\d+[.)]|[-*•])\s/.test(l)).length >= 3);

  async function sendToAgents(text: string, attachmentIds: string[]): Promise<boolean> {
    if (handingOff) return false;
    setHandoffError(null);
    setHandingOff(true);
    try {
      await handOff(chatId, text, attachmentIds);
      await queryClient.invalidateQueries({ queryKey: chatKeys.messages(chatId) });
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      return true;
    } catch (error) {
      setHandoffError(error);
      return false;
    } finally {
      setHandingOff(false);
    }
  }

  async function chooseModel(id: string | null) {
    const previous = modelOverride;
    setModelError(null);
    setModelOverride(id);
    try {
      const updated = await updateChat(chatId, { model_config_id: id });
      queryClient.setQueryData(chatKeys.detail(chatId), updated);
    } catch (error) {
      setModelOverride(previous); // show the model the server really has
      setModelError(error);
    }
  }

  async function choosePersona(id: string | null) {
    setModelError(null);
    try {
      const updated = await updateChat(chatId, { persona_id: id });
      queryClient.setQueryData(chatKeys.detail(chatId), updated);
    } catch (error) {
      setModelError(error);
    }
  }

  async function toggleLearning() {
    if (!chat.data) return;
    setModelError(null);
    try {
      const updated = await updateChat(chatId, { learn_memory: !chat.data.learn_memory });
      queryClient.setQueryData(chatKeys.detail(chatId), updated);
    } catch (error) {
      setModelError(error);
    }
  }

  function retry(failedAssistantId: string) {
    const index = thread.messages.findIndex((m) => m.id === failedAssistantId);
    const question = thread.messages
      .slice(0, index)
      .reverse()
      .find((m) => m.role === "user");
    if (question) {
      const ids = (question.attachments ?? []).map((a) => a.id);
      void thread.send(question.content, selectedModel, ids);
    }
  }

  function submit(message: AppendMessage) {
    const text = message.content
      .map((part) => (part.type === "text" ? part.text : ""))
      .join("")
      .trim();
    if (!text) return;
    const mention = agentTask.match(text);
    void (async () => {
      const kept = await files.take(); // waits for files still uploading
      const ids = kept.map((a) => a.id);
      if (mention) {
        // «@Кодер почини…»: that agent's task with the files (its page opens); the chat stays as it was.
        setHandoffError(null);
        await agentTask.start(mention, ids).catch((e: unknown) => {
          setHandoffError(e);
          setDraft(text);
          files.restore(kept);
        });
        return;
      }
      if (agentsMode) {
        // the photos go along: into the task's folder and to the agents' models
        if (!(await sendToAgents(text, ids))) {
          setDraft(text);
          files.restore(kept);
        }
        return;
      }
      const accepted = await thread.send(
        text,
        selectedModel,
        kept.map((a) => a.id),
      );
      // Not accepted (network, budget, …): the typed text and the files come back.
      if (!accepted) {
        setDraft(text);
        files.restore(kept);
      }
    })();
  }

  // The server keeps the line (a message sent while an answer is written waits and is answered
  // right after): with a queue the box stays usable during an answer, and every send goes here.
  const queue = useMemo(
    () => ({
      items: [],
      steerItems: [],
      enqueue: (message: AppendMessage) => submitRef.current(message),
      steer: (message: AppendMessage) => submitRef.current(message),
      move: () => {},
      edit: () => {},
      remove: () => {},
    }),
    [],
  );
  const submitRef = useRef(submit);
  useEffect(() => {
    submitRef.current = submit;
  });

  /** A voice message: the recording is attached, its text is the message (in line if busy). */
  async function sendVoice(voice: VoiceMessage) {
    setHandoffError(null);
    spokenQuestion.current = true; // voice conversation: read the answer aloud
    let audio: AttachmentOut;
    try {
      audio = await uploadAttachment(chatId, new File([voice.audio], voice.filename, { type: voice.audio.type }));
    } catch (error) {
      setHandoffError(error);
      setDraft(voice.text); // the words are not lost
      return;
    }
    const kept = await files.take();
    const accepted = await thread.send(voice.text, selectedModel, [...kept.map((a) => a.id), audio.id]);
    if (!accepted) {
      setDraft(voice.text);
      files.restore(kept);
    }
  }

  const runtime = useExternalStoreRuntime<MessageOut>({
    messages: thread.messages,
    isRunning: thread.isRunning,
    convertMessage: toThreadMessage,
    queue,
    // Return at once (send() reports its own errors; isRunning comes from our store).
    onNew: async (message: AppendMessage) => submit(message),
    // assistant-ui treats a send whose parent is not its latest message as an edit (this can
    // happen right after a refetch). We have no branches: an "edit" is a new message —
    // without this handler such a message was silently dropped.
    onEdit: async (message: AppendMessage) => submit(message),
    onCancel: thread.cancel,
  });

  const error = thread.sendError ?? handoffError ?? modelError;
  const sendError = error ? toMessage(error) : null;
  const offProvider = disabledProvider(error);
  const loadFailed = Boolean(thread.loadError) && thread.messages.length === 0;
  const disabled = noModels || loadFailed;

  return (
    <MessagesById.Provider value={byId}>
      <AnsweredRuns.Provider value={answeredRuns}>
        <RetryContext.Provider value={retry}>
          <AssistantRuntimeProvider runtime={runtime}>
            {/* Files dropped anywhere on the chat are attached. */}
            <ChatFrame
              kind="chat"
              title={chat.data ? chatTitle(chat.data.title) : ""}
              actions={chat.data && <ChatActions item={{ kind: "chat", id: chat.data.id }} title={chatTitle(chat.data.title)} starredAt={chat.data.starred_at} projectId={chat.data.project_id} />}
              panel={
                <ChatPanel
                  chat={chat.data}
                  messages={thread.messages}
                  persona={persona}
                  model={answeringModel}
                  project={chat.data?.project_id ? <ChatProject projectId={chat.data.project_id} /> : undefined}
                />
              }
            >
            <ThreadPrimitive.Root className="relative flex min-h-0 flex-1 flex-col" {...files.dropProps}>
              {files.dropOverlay}
              {/* Older messages no longer fit the model's context: they live on as a summary. */}
              {chat.data?.summary_updated_at && <SummaryNotice chatId={chatId} count={chat.data.summary_messages ?? 0} />}

              {/* A log: screen readers read new messages; aria-busy holds them while an answer streams. */}
              <ThreadPrimitive.Viewport
                role="log"
                aria-live="polite"
                aria-relevant="additions"
                aria-busy={thread.isRunning}
                aria-label={t("messages")}
                className="flex min-h-0 flex-1 flex-col overflow-y-auto"
              >
                <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-1 py-6">
                  {thread.isLoading && (
                    <div role="status" className="mx-auto flex w-full max-w-3xl flex-col gap-5 py-6">
                      <span className="sr-only">{tc("loading")}</span>
                      <Skeleton className="ml-auto h-10 w-2/5 rounded-2xl" />
                      <div className="flex flex-col gap-2">
                        <Skeleton className="h-3.5 w-full" />
                        <Skeleton className="h-3.5 w-11/12" />
                        <Skeleton className="h-3.5 w-3/5" />
                      </div>
                    </div>
                  )}
                  {loadFailed && (
                    <div role="alert" className="m-auto flex max-w-sm flex-col items-center gap-2 text-center text-sm">
                      <p>{toMessage(thread.loadError).message}</p>
                      <Button variant="outline" size="sm" onClick={thread.reload}>
                        <RotateCcw /> {tc("retry")}
                      </Button>
                    </div>
                  )}
                  {!thread.isLoading && !loadFailed && (
                    <ThreadPrimitive.Empty>
                      <div className="m-auto flex w-full flex-col gap-6">
                        <ChatWelcome noModels={noModels} />
                      </div>
                    </ThreadPrimitive.Empty>
                  )}
                  <ThreadPrimitive.Messages components={{ UserMessage, AssistantMessage }} />
                </div>
              </ThreadPrimitive.Viewport>

              <div className="relative mx-auto flex w-full max-w-3xl flex-col gap-2 pt-2">
                <ThreadPrimitive.ScrollToBottom asChild>
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label={t("scrollDown")}
                    className="absolute -top-11 left-1/2 -translate-x-1/2 shadow-md disabled:invisible"
                  >
                    <ArrowDown />
                  </Button>
                </ThreadPrimitive.ScrollToBottom>
                {sendError && (
                  <div
                    role="alert"
                    className="flex items-center justify-between gap-2 border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm"
                  >
                    <span>{sendError.message}</span>
                    {offProvider && (
                      <TurnOnProvider
                        size="sm"
                        provider={offProvider}
                        onDone={() => {
                          thread.clearSendError();
                          setModelError(null);
                        }}
                      />
                    )}
                    <button
                      type="button"
                      className="text-xs underline"
                      onClick={() => {
                        thread.clearSendError();
                        setHandoffError(null);
                        setModelError(null);
                      }}
                    >
                      {t("dismiss")}
                    </button>
                  </div>
                )}
                {looksComplex && !agentsMode && lastUser && (
                  <div className="flex flex-wrap items-center justify-between gap-2 border bg-accent/50 px-3 py-2 text-sm">
                    <span>{t("suggestAgents")}</span>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={handingOff}
                      onClick={() => void sendToAgents(lastUser.content, (lastUser.attachments ?? []).map((a) => a.id))}
                    >
                      <Network /> {t("handOff")}
                    </Button>
                  </div>
                )}
                {files.notice}
                <Composer
                  disabled={disabled}
                  agents={agentsMode}
                  onAgentsChange={setAgentsMode}
                  attach={files.button({ disabled })}
                  onAttach={files.pick}
                  chips={files.chips}
                  onPaste={files.onPaste}
                  onVoice={agentsMode ? undefined : sendVoice}
                  onVoiceMode={agentsMode || !voice.available ? undefined : voice.open}
                  menu={
                    models.data && models.data.length > 0 && !agentsMode ? (
                      // Phones: the same three, each with its name, in the «+» sheet.
                      <>
                        {personas.data && personas.data.length > 0 && chat.data && (
                          <MenuRow label={tPersonas("role")}>
                            <PersonaPicker wide personas={personas.data} value={chat.data.persona_id ?? null} onChange={(id) => void choosePersona(id)} />
                          </MenuRow>
                        )}
                        <MenuRow label={t("model")}>
                          <ModelPicker wide models={models.data} value={selectedModel} onChange={chooseModel} />
                        </MenuRow>
                        {chat.data && (
                          <button
                            type="button"
                            role="switch"
                            aria-checked={chat.data.learn_memory !== false}
                            onClick={() => void toggleLearning()}
                            className="flex min-h-11 items-center gap-3 rounded-lg text-left text-sm"
                            data-testid="chat-learn-memory-menu"
                          >
                            <Sparkles className={cn("size-5", chat.data.learn_memory === false && "opacity-40")} aria-hidden />
                            <span className="flex-1">
                              {chat.data.learn_memory !== false ? tMemory("learnSwitchOn") : tMemory("learnSwitchOff")}
                            </span>
                          </button>
                        )}
                      </>
                    ) : undefined
                  }
                  model={
                    models.data && models.data.length > 0 && !agentsMode ? (
                      // Role, model and memory on a wide screen.
                      <>
                        {personas.data && personas.data.length > 0 && chat.data && (
                          <PersonaPicker
                            personas={personas.data}
                            value={chat.data.persona_id ?? null}
                            onChange={(id) => void choosePersona(id)}
                          />
                        )}
                        <ModelPicker models={models.data} value={selectedModel} onChange={chooseModel} />
                        {chat.data && (
                          <Button
                            type="button"
                            size="icon"
                            variant="ghost"
                            aria-pressed={chat.data.learn_memory !== false}
                            aria-label={tMemory("chatLearn")}
                            title={chat.data.learn_memory !== false ? tMemory("chatLearn") : tMemory("chatLearnOff")}
                            onClick={() => void toggleLearning()}
                            className={cn(chat.data.learn_memory === false && "opacity-40")}
                            data-testid="chat-learn-memory"
                          >
                            <Sparkles />
                          </Button>
                        )}
                      </>
                    ) : undefined
                  }
                />
                <DraftRestorer draft={draft} onRestored={clearDraft} />
                {voice.screen}
              </div>
            </ThreadPrimitive.Root>
            </ChatFrame>
          </AssistantRuntimeProvider>
        </RetryContext.Provider>
      </AnsweredRuns.Provider>
    </MessagesById.Provider>
  );
}
