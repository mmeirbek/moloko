"use client";

import type { MessageOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef } from "react";

import { Mic, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { VoiceOrb } from "@/features/voice/orb/voice-orb";
import { cn } from "@/lib/utils";

import type { Phase } from "./turns";
import type { Timings, useConversation } from "./use-conversation";

type Conversation = ReturnType<typeof useConversation>;

/** The answer to the owner's last question (live while it streams), for the subtitle. */
function liveAnswer(messages: MessageOut[]): string {
  const last = messages.at(-1);
  if (!last || last.role !== "assistant") return "";
  const text = last.content.replace(/```[\s\S]*?(```|$)/g, " … ").trim();
  return text.length > 280 ? `…${text.slice(-280)}` : text;
}

const ORB: Record<Phase, string> = {
  off: "border-border",
  listening: "border-sky/60 bg-sky/10",
  hearing: "border-grass bg-grass/15",
  transcribing: "border-grass/60 bg-grass/10 animate-pulse",
  thinking: "border-border bg-muted animate-pulse",
  speaking: "border-sky bg-sky/20",
  paused: "border-border bg-muted",
};

/**
 * Voice mode (Sprint 21): a calm full screen over the chat — a big circle that shows who has
 * the turn, what was heard and what moloko is saying, and one big button to end. Built for the
 * phone first (thumb reach, safe areas); the same on a desktop.
 */
export function VoiceModeScreen({
  conversation,
  messages,
  title,
  showTimings,
  orb: showOrb,
  onClose,
}: {
  conversation: Conversation;
  messages: MessageOut[];
  /** The chat's role and model, so it is clear who is talking. */
  title: string;
  showTimings: boolean;
  /** The living orb (issue #104); off = the simple circle. */
  orb: boolean;
  onClose: () => void;
}) {
  const t = useTranslations("voiceMode");
  const { state, heard, timings, resume, onLevel, emotion, speechLevel } = conversation;
  const dialog = useRef<HTMLDialogElement>(null);
  const orb = useRef<HTMLDivElement>(null);
  const micLevel = useRef(0);
  const phase = state.phase;

  useEffect(() => {
    const d = dialog.current;
    if (d && !d.open) d.showModal();
  }, []);

  // The circle breathes with the microphone level (set on the element: no re-render per frame).
  useEffect(() => {
    onLevel((level) => {
      micLevel.current = level;
      orb.current?.style.setProperty("--level", String(level));
    });
    return () => onLevel(null);
  }, [onLevel]);

  // The orb swells with whoever has the turn: moloko while it speaks, the owner otherwise.
  const level = useCallback(() => (phase === "speaking" ? speechLevel() : micLevel.current), [phase, speechLevel]);

  const answer = phase === "thinking" || phase === "speaking" ? liveAnswer(messages) : "";
  const noticeKey = state.notice ? (`notices.${state.notice}` as Parameters<typeof t>[0]) : null;

  return (
    <dialog
      ref={dialog}
      onCancel={(e) => {
        e.preventDefault(); // Escape ends the conversation the same way the button does
        onClose();
      }}
      aria-labelledby="voice-mode-status"
      className="fixed inset-0 m-0 flex h-dvh max-h-none w-screen max-w-none flex-col items-center bg-background p-0 text-foreground backdrop:bg-background"
      data-testid="voice-mode"
    >
      <header className="flex w-full items-center justify-center px-6 pt-[max(1.5rem,env(safe-area-inset-top))] text-sm text-muted-foreground">
        <span className="truncate">{title}</span>
      </header>

      <div className="flex w-full max-w-xl flex-1 flex-col items-center justify-center gap-8 px-6">
        {showOrb ? (
          <VoiceOrb phase={phase} emotion={emotion} level={level} className="-my-8 size-72 sm:size-80" />
        ) : (
          <div
            ref={orb}
            aria-hidden
            className={cn(
              "flex size-44 items-center justify-center rounded-full border-4 sm:size-56",
              ORB[phase],
            )}
            style={{
              transform: phase === "hearing" || phase === "listening" ? "scale(calc(1 + var(--level, 0) * 0.25))" : undefined,
              transition: "transform 80ms linear, background-color 300ms, border-color 300ms",
            }}
          >
            {phase === "speaking" ? (
              <span className="flex h-10 items-end gap-1.5">
                {[0, 1, 2, 3].map((i) => (
                  <span key={i} className="w-2 animate-pulse rounded-full bg-sky" style={{ height: `${[60, 100, 75, 45][i]}%`, animationDelay: `${i * 150}ms` }} />
                ))}
              </span>
            ) : (
              <Mic className={cn("size-12", phase === "hearing" ? "text-grass" : "text-muted-foreground")} />
            )}
          </div>
        )}

        <p id="voice-mode-status" role="status" aria-live="polite" className="text-xl font-medium">
          {t(`phase.${phase}`)}
        </p>

        <div className="flex min-h-24 w-full flex-col gap-3 text-center">
          {heard && <p className="text-base text-muted-foreground">«{heard}»</p>}
          {answer && <p className="text-lg leading-relaxed">{answer}</p>}
          {noticeKey && t.has(noticeKey) && (
            <p role="alert" className="text-sm text-destructive">
              {t(noticeKey)}
            </p>
          )}
        </div>
      </div>

      <footer className="flex w-full flex-col items-center gap-4 px-6 pb-[max(2rem,env(safe-area-inset-bottom))]">
        {phase === "paused" && (
          <Button className="h-14 w-full max-w-xs text-base" onClick={() => void resume()} data-testid="voice-mode-resume">
            <Mic /> {t("resume")}
          </Button>
        )}
        <button
          type="button"
          onClick={onClose}
          aria-label={t("end")}
          title={t("end")}
          className="flex size-20 items-center justify-center rounded-full bg-destructive text-destructive-foreground shadow-lg outline-none focus-visible:ring-4 focus-visible:ring-ring active:scale-95"
          data-testid="voice-mode-end"
        >
          <X className="size-9" />
        </button>
        {showTimings && timings && <TimingsLine timings={timings} />}
      </footer>
    </dialog>
  );
}

function TimingsLine({ timings }: { timings: Timings }) {
  const t = useTranslations("voiceMode");
  const s = (ms: number) => (Math.max(0, ms) / 1000).toFixed(1);
  return (
    <p className="font-mono text-xs text-muted-foreground tabular-nums" data-testid="voice-mode-timings">
      {t("timings", { total: s(timings.total), stt: s(timings.stt), model: s(timings.model), voice: s(timings.voice) })}
    </p>
  );
}
