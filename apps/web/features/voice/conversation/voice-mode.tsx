"use client";

import type { MessageOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { ArrowUp, Mic, MicOff, Plus, Settings2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { VoiceOrb } from "@/features/voice/orb/voice-orb";
import { cn } from "@/lib/utils";

import { VoiceModeSettingsBlock } from "./settings-block";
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

/** A round 48 px button of the bottom row (the finger gets 44 px or more). */
const ROUND =
  "flex size-12 shrink-0 items-center justify-center rounded-full outline-none transition-colors focus-visible:ring-4 focus-visible:ring-ring active:scale-95 [&_svg]:size-5";

/**
 * Voice mode (Sprint 21; layout after the owner's ChatGPT reference, issue #116): a full screen
 * over the chat — black at night, white by day — with the orb large in the middle, a minimal top
 * bar (who is talking, settings) and one bottom row: «+ Ask…» to type a question instead of saying
 * it, the microphone's mute button and ✕ to end. The phase is a small line under the orb.
 */
export function VoiceModeScreen({
  conversation,
  messages,
  title,
  showTimings,
  orb: showOrb,
  onClose,
  onSettingsChanged,
}: {
  conversation: Conversation;
  messages: MessageOut[];
  /** The chat's role and model, so it is clear who is talking. */
  title: string;
  showTimings: boolean;
  /** The living orb (issue #104); off = the simple circle. */
  orb: boolean;
  onClose: () => void;
  /** The settings sheet was closed: read the device's voice mode settings again. */
  onSettingsChanged?: () => void;
}) {
  const t = useTranslations("voiceMode");
  const { state, heard, timings, resume, onLevel, emotion, speechLevel, muted, setMuted, say, setTyping } = conversation;
  const dialog = useRef<HTMLDialogElement>(null);
  const orb = useRef<HTMLDivElement>(null);
  const micLevel = useRef(0);
  const [typed, setTyped] = useState("");
  const [typingFocus, setTypingFocus] = useState(false);
  const [settings, setSettings] = useState(false);
  const phase = state.phase;

  useEffect(() => {
    const d = dialog.current;
    if (d && !d.open) d.showModal();
  }, []);

  // While the owner types a question moloko does not start talking by itself.
  useEffect(() => setTyping(typingFocus || typed.trim() !== ""), [typingFocus, typed, setTyping]);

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
  const micDenied = state.notice === "micDenied";
  // iPhone and iPad: the microphone is allowed in the phone's settings, not on the page.
  const notice = micDenied && isIos() ? "micDeniedIos" : state.notice;
  const noticeKey = notice ? (`notices.${notice}` as Parameters<typeof t>[0]) : null;
  const status = muted && (phase === "listening" || phase === "hearing") ? t("muted") : t(`phase.${phase}`);

  function send() {
    const text = typed.trim();
    if (!text) return;
    setTyped("");
    void say(text);
  }

  return (
    <dialog
      ref={dialog}
      onCancel={(e) => {
        e.preventDefault(); // Escape ends the conversation the same way the button does
        onClose();
      }}
      aria-labelledby="voice-mode-status"
      // Light: white (like ChatGPT by day); dark: black. With the keyboard open it fits above it.
      className="fixed inset-0 m-0 flex h-dvh max-h-none w-screen max-w-none flex-col items-center bg-white p-0 text-foreground backdrop:bg-white keyboard-open:h-(--vvh) dark:bg-black dark:backdrop:bg-black"
      data-testid="voice-mode"
    >
      <header className="flex w-full items-center justify-between gap-3 pt-[max(0.75rem,env(safe-area-inset-top))] pr-[max(1rem,env(safe-area-inset-right))] pl-[max(1.25rem,env(safe-area-inset-left))]">
        <span className="min-w-0 truncate text-sm text-muted-foreground">{title}</span>
        <button
          type="button"
          onClick={() => setSettings(true)}
          aria-label={t("settingsOpen")}
          title={t("settingsOpen")}
          className={cn(ROUND, "size-11 border border-foreground/20 hover:bg-foreground/5")}
          data-testid="voice-mode-settings-open"
        >
          <Settings2 />
        </button>
      </header>

      {/* pt: room as tall as the lines under the orb, so the orb itself sits in the middle. */}
      <div className="flex min-h-0 w-full max-w-xl flex-1 flex-col items-center justify-center gap-3 px-6 pt-20 [@media(max-height:600px)]:pt-0">
        {showOrb ? (
          <VoiceOrb phase={phase} emotion={emotion} level={level} className="-my-6 size-80 max-h-[45dvh] max-w-[90vw] sm:size-96" />
        ) : (
          <div
            ref={orb}
            aria-hidden
            className={cn("flex size-44 items-center justify-center rounded-full border-4 sm:size-56", ORB[phase])}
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

        <p id="voice-mode-status" role="status" aria-live="polite" className="text-sm text-muted-foreground">
          {status}
        </p>

        <div className="flex min-h-16 w-full flex-col gap-2 overflow-hidden text-center">
          {heard && <p className="line-clamp-2 text-sm text-muted-foreground">«{heard}»</p>}
          {answer && <p className="line-clamp-4 text-base leading-relaxed">{answer}</p>}
          {noticeKey && t.has(noticeKey) && (
            <p role="alert" className="text-sm text-destructive">
              {t(noticeKey)}
            </p>
          )}
        </div>
      </div>

      <footer className="flex w-full max-w-xl flex-col items-center gap-3 pt-2 pr-[max(1rem,env(safe-area-inset-right))] pb-[max(1.25rem,env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] keyboard-open:pb-2">
        {/* Without the microphone typing stays the main way; trying again is the quiet option. */}
        {phase === "paused" &&
          (micDenied ? (
            <Button variant="outline" className="h-11 rounded-full" onClick={() => void resume()} data-testid="voice-mode-resume">
              <Mic /> {t("retryMic")}
            </Button>
          ) : (
            <Button className="h-12 w-full max-w-xs rounded-full text-base" onClick={() => void resume()} data-testid="voice-mode-resume">
              <Mic /> {t("resume")}
            </Button>
          ))}
        <div className="flex w-full items-center gap-3">
          <form
            className="flex h-12 min-w-0 flex-1 items-center gap-2 rounded-full border border-foreground/25 pr-1.5 pl-4 transition-colors focus-within:border-ring"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            {/* «+» as in the reference: a tap on it starts typing. */}
            <label htmlFor="voice-mode-ask" className="shrink-0 text-muted-foreground">
              <Plus className="size-5" aria-hidden />
            </label>
            <input
              id="voice-mode-ask"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              onFocus={() => setTypingFocus(true)}
              onBlur={() => setTypingFocus(false)}
              placeholder={t("ask")}
              aria-label={t("askLabel")}
              enterKeyHint="send"
              autoComplete="off"
              className="h-full min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-muted-foreground"
              data-testid="voice-mode-ask"
            />
            {typed.trim() && (
              <button
                type="submit"
                aria-label={t("askSend")}
                title={t("askSend")}
                className="relative hit-area flex size-9 shrink-0 items-center justify-center rounded-full bg-foreground text-background outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <ArrowUp className="size-4" />
              </button>
            )}
          </form>
          <button
            type="button"
            onClick={() => setMuted(!muted)}
            aria-pressed={muted}
            aria-label={muted ? t("unmute") : t("mute")}
            title={muted ? t("unmute") : t("mute")}
            className={cn(
              ROUND,
              muted ? "bg-destructive/15 text-destructive ring-1 ring-destructive/40" : "border border-foreground/25 hover:bg-foreground/5",
            )}
            data-testid="voice-mode-mute"
          >
            <MicOff />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("end")}
            title={t("end")}
            className={cn(ROUND, "bg-foreground text-background shadow-sm hover:bg-foreground/90")}
            data-testid="voice-mode-end"
          >
            <X />
          </button>
        </div>
        {showTimings && timings && <TimingsLine timings={timings} />}
      </footer>

      <Dialog
        open={settings}
        onClose={() => {
          setSettings(false);
          onSettingsChanged?.();
        }}
        labelledBy="voice-mode-settings-title"
        data-testid="voice-mode-settings-sheet"
      >
        <div className="flex flex-col gap-2 px-5 pb-5 [&>fieldset]:mt-0 [&>fieldset]:min-w-0 [&>fieldset]:border-t-0 [&_select]:max-w-full">
          <h2 id="voice-mode-settings-title" className="sr-only">
            {t("settings.title")}
          </h2>
          <VoiceModeSettingsBlock />
          <Button className="mt-3 self-end" onClick={() => setSettings(false)}>
            {t("settingsClose")}
          </Button>
        </div>
      </Dialog>
    </dialog>
  );
}

function TimingsLine({ timings }: { timings: Timings }) {
  const t = useTranslations("voiceMode");
  const s = (ms: number) => (Math.max(0, ms) / 1000).toFixed(1);
  return (
    <p className="font-mono text-xs text-muted-foreground tabular-nums" data-testid="voice-mode-timings">
      {t("timings", {
        total: s(timings.total),
        pause: s(timings.pause),
        stt: s(timings.stt),
        model: s(timings.model),
        clause: s(timings.clause),
        voice: s(timings.voice),
      })}
    </p>
  );
}

function isIos(): boolean {
  if (typeof navigator === "undefined") return false;
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
}
