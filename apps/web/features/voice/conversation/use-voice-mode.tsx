"use client";

import { useTranslations } from "next-intl";
import { useState, useSyncExternalStore } from "react";

import type { useChatThread } from "@/features/chat/use-chat-thread";

import { voiceModeSupported } from "./audio";
import { loadVoiceMode } from "./settings";
import { useConversation } from "./use-conversation";
import { VoiceModeScreen } from "./voice-mode";

const noSubscribe = () => () => {};
const voiceModeAvailable = () => voiceModeSupported() && loadVoiceMode().enabled;

/**
 * The hands-free voice conversation over one chat (its role and model), for every screen that
 * offers it: an open chat, a new chat (the chat is made in the same tap) and a task's chat.
 * `open()` must run inside the owner's tap: iOS unlocks sound only there.
 */
export function useVoiceMode({
  chatId,
  thread,
  model,
  title,
  onClosed,
}: {
  chatId: string;
  thread: ReturnType<typeof useChatThread>;
  model: string | null;
  title: string;
  onClosed?: () => void;
}) {
  const tv = useTranslations("voiceMode");
  const available = useSyncExternalStore(noSubscribe, voiceModeAvailable, () => false);
  const conversation = useConversation({ chatId, thread, model, codeNote: tv("codeNote") });
  const [shown, setShown] = useState<{ showTimings: boolean; orb: boolean } | null>(null);

  function open() {
    const settings = loadVoiceMode();
    conversation.open(settings.silenceMs); // first: still inside the tap
    setShown({ showTimings: settings.showTimings, orb: settings.orb });
  }
  function settingsChanged() {
    const settings = loadVoiceMode();
    conversation.setSilence(settings.silenceMs);
    setShown({ showTimings: settings.showTimings, orb: settings.orb });
  }
  function close() {
    conversation.close();
    setShown(null);
    onClosed?.();
  }

  const screen = shown ? (
    <VoiceModeScreen
      conversation={conversation}
      messages={thread.messages}
      title={title}
      showTimings={shown.showTimings}
      orb={shown.orb}
      onClose={close}
      onSettingsChanged={settingsChanged}
    />
  ) : null;
  return { available, open, screen };
}
