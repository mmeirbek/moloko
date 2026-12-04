"use client";

import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

import { Square, Volume2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { readAloud, speakingNow, stopSpeaking, subscribeSpeaking } from "@/features/voice/read-aloud";

/** Read an answer aloud (Sprint 15): the server's voice, else the device's own. */
export function ReadAloudButton({ id, text }: { id: string; text: string }) {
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
