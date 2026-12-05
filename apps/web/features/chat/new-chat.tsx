"use client";

import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useAui,
  useExternalStoreRuntime,
  type AppendMessage,
  type ThreadMessageLike,
} from "@assistant-ui/react";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { disabledProvider, useErrorMessage } from "@/features/auth/use-error-message";
import { GettingStarted } from "@/features/onboarding/getting-started";
import { useVoiceMode } from "@/features/voice/conversation/use-voice-mode";
import { chatKeys, createChat, deleteChat, sendMessage, uploadAttachment } from "@/lib/api/chat";
import { handOff } from "@/lib/api/runs";

import { useComposerAttachments } from "./attachments";
import { Composer, MenuRow } from "./composer";
import { ModelPicker, modelLabel } from "./model-picker";
import { TurnOnProvider } from "./provider-off";
import { sharedDraft } from "./shared-draft";
import { useAgentTask } from "./use-agent-task";
import { useChatThread } from "./use-chat-thread";
import { usePickerModels } from "./use-models";
import { ChatWelcome } from "./welcome";

const NO_MESSAGES: ThreadMessageLike[] = [];

/** Puts the text back when the first message did not get through. */
function DraftRestorer({ draft }: { draft: string | null }) {
  const aui = useAui();
  useEffect(() => {
    if (draft !== null && !aui.composer().getState().text) aui.composer().setText(draft);
  }, [aui, draft]);
  return null;
}

/**
 * Text shared from another app (phone app share, PWA share target: `?title=&text=&url=`) starts
 * in the empty composer. The query stays in the address; the first message moves on to the chat.
 */
function SharedTextFiller() {
  const aui = useAui();
  useEffect(() => {
    const shared = sharedDraft(window.location.search);
    if (shared && !aui.composer().getState().text) aui.composer().setText(shared);
  }, [aui]);
  return null;
}

/**
 * A new conversation, like Claude's start page: a greeting and the composer in the middle
 * (phones: the composer at the bottom, like ChatGPT).
 * The chat is created on the server by the first message (or the first attached file), so
 * "New chat" never leaves empty chats behind. Once the server has the message, the open chat
 * takes over and follows the answer as it is written.
 */
export function NewChat() {
  const t = useTranslations("chat");
  const toMessage = useErrorMessage();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { models, noModels } = usePickerModels();
  const [model, setModel] = useState<string | null>(null);
  const [agentsMode, setAgentsMode] = useState(false);
  const agentTask = useAgentTask();
  const creating = useRef<Promise<string> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [draft, setDraft] = useState<string | null>(null);

  function ensureChat(): Promise<string> {
    creating.current ??= createChat({ model_config_id: model }).then(
      (chat) => {
        void queryClient.invalidateQueries({ queryKey: chatKeys.list });
        return chat.id;
      },
      (e: unknown) => {
        creating.current = null; // let the next try create it
        throw e;
      },
    );
    return creating.current;
  }

  const files = useComposerAttachments({ upload: async (file, opts) => uploadAttachment(await ensureChat(), file, opts) });

  // Voice mode right from here (like ChatGPT): the tap opens it — iOS unlocks sound only inside
  // the tap — and makes the chat it talks in. Closing it opens that chat; a chat where nothing
  // was said is removed again (a new chat never leaves empty chats behind).
  const [voiceChat, setVoiceChat] = useState("");
  const voiceThread = useChatThread(voiceChat);
  const answering = models.data?.find((m) => (model ? m.id === model : m.is_default));
  const voice = useVoiceMode({
    chatId: voiceChat,
    thread: voiceThread,
    model,
    title: answering ? modelLabel(answering) : "",
    onClosed: () => {
      if (!voiceChat) return;
      if (voiceThread.messages.length > 0) {
        void queryClient.invalidateQueries({ queryKey: chatKeys.list });
        router.push(`/chat/${voiceChat}`);
        return;
      }
      void deleteChat(voiceChat).catch(() => undefined);
      creating.current = null;
      setVoiceChat("");
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
    },
  });
  function startVoice() {
    voice.open(); // first: still inside the tap
    ensureChat().then(setVoiceChat, (e: unknown) => setError(e));
  }

  async function submit(message: AppendMessage) {
    const text = message.content
      .map((part) => (part.type === "text" ? part.text : ""))
      .join("")
      .trim();
    if (!text || busy) return;
    setBusy(true);
    setError(null);
    const mention = agentTask.match(text);
    const kept = await files.take(); // waits for files still uploading
    if (mention) {
      // «@Кодер почини…»: that agent's task with the files, no chat.
      try {
        await agentTask.start(
          mention,
          kept.map((a) => a.id),
        );
      } catch (e) {
        setError(e);
        setDraft(text);
        files.restore(kept);
        setBusy(false);
      }
      return;
    }
    try {
      const id = await ensureChat();
      if (agentsMode) {
        await handOff(
          id,
          text,
          kept.map((a) => a.id),
        );
      } else {
        // Wait only until the server has saved the message, then hand over to the open chat
        // (the answer keeps being written on the server and the chat attaches to it).
        const stream = new AbortController();
        let accepted = false;
        await sendMessage(
          id,
          { content: text, model_config_id: model, attachment_ids: kept.map((a) => a.id) },
          {
            onCreated: () => {
              accepted = true;
              stream.abort();
            },
          },
          stream.signal,
        ).catch((e: unknown) => {
          if (!accepted) throw e;
        });
        if (!accepted) throw new Error(t("notSent"));
      }
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      router.push(`/chat/${id}`);
    } catch (e) {
      setError(e);
      setDraft(text);
      files.restore(kept);
      setBusy(false);
    }
  }

  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: NO_MESSAGES,
    isRunning: false,
    convertMessage: (m) => m,
    onNew: async (message: AppendMessage) => void submit(message),
  });

  const shownError = error;
  const offProvider = disabledProvider(shownError);

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="relative flex h-full min-h-0 flex-col overflow-y-auto" {...files.dropProps}>
        {files.dropOverlay}
        {/* Phones (owner's ChatGPT reference): the greeting in the middle, the one-line composer at the bottom. */}
        <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-6 px-1 py-8 max-sm:gap-3 max-sm:pt-4 max-sm:pb-0">
          <ChatWelcome noModels={noModels} className="max-sm:my-auto" />
          {shownError ? (
            <div
              role="alert"
              className="max-sm:order-2 flex items-center justify-between gap-2 border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm"
            >
              <span>{toMessage(shownError).message}</span>
              {offProvider && <TurnOnProvider size="sm" provider={offProvider} onDone={() => setError(null)} />}
              <button
                type="button"
                className="text-xs underline"
                onClick={() => {
                  setError(null);
                }}
              >
                {t("dismiss")}
              </button>
            </div>
          ) : null}
          {files.notice && <div className="max-sm:order-2">{files.notice}</div>}
          <Composer
            className="max-sm:order-2"
            disabled={noModels || busy}
            agents={agentsMode}
            onAgentsChange={setAgentsMode}
            attach={files.button({ disabled: noModels || busy })}
            onAttach={files.pick}
            chips={files.chips}
            onPaste={files.onPaste}
            onVoiceMode={agentsMode || !voice.available ? undefined : startVoice}
            model={
              models.data && models.data.length > 0 && !agentsMode ? (
                <ModelPicker models={models.data} value={model} onChange={setModel} />
              ) : undefined
            }
            menu={
              models.data && models.data.length > 0 && !agentsMode ? (
                <MenuRow label={t("model")}>
                  <ModelPicker wide models={models.data} value={model} onChange={setModel} />
                </MenuRow>
              ) : undefined
            }
          />
          <DraftRestorer draft={draft} />
          <SharedTextFiller />
          <GettingStarted className="mt-2 max-sm:order-1" />
          {voice.screen}
        </div>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
