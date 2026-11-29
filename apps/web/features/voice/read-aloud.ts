"use client";

import { ApiError } from "@/lib/api/errors";
import { speakAudio } from "@/lib/api/voice";

/*
 * Reading answers aloud (Sprint 15). One thing speaks at a time. The server's voice first
 * (local Kokoro or the owner's provider, the role's voice); when there is none, the device's
 * own voice (Web Speech API) in the language of the text.
 */

let current: { stop: () => void } | null = null;
const listeners = new Set<(id: string | null) => void>();
let speakingId: string | null = null;

function setSpeaking(id: string | null) {
  speakingId = id;
  for (const l of listeners) l(id);
}

export function subscribeSpeaking(listener: (id: string | null) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const speakingNow = () => speakingId;

export function stopSpeaking() {
  current?.stop();
  current = null;
  setSpeaking(null);
}

/** BCP-47 for the device's voice: a rough guess, like the server's (services/tts.py). */
export function languageOf(text: string): string {
  const sample = text.slice(0, 400);
  if (/[Ѐ-ӿ]/.test(sample)) return "ru-RU";
  if (/[぀-ヿ]/.test(sample)) return "ja-JP";
  if (/[一-鿿]/.test(sample)) return "zh-CN";
  return "en-US";
}

function deviceVoice(id: string, text: string): boolean {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return false;
  const utterance = new SpeechSynthesisUtterance(text.replace(/```[\s\S]*?```/g, " ").slice(0, 4000));
  utterance.lang = languageOf(text);
  utterance.onend = () => {
    if (speakingId === id) setSpeaking(null);
  };
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
  current = { stop: () => window.speechSynthesis.cancel() };
  return true;
}

/** Read one chat message aloud. Resolves when playback started (or failed). */
export async function readAloud(id: string, text: string): Promise<"server" | "device" | "none"> {
  stopSpeaking();
  setSpeaking(id);
  try {
    const { audio } = await speakAudio({ message_id: id });
    if (speakingId !== id) return "none"; // stopped meanwhile
    const url = URL.createObjectURL(audio);
    const player = new Audio(url);
    const done = () => {
      URL.revokeObjectURL(url);
      if (speakingId === id) setSpeaking(null);
    };
    player.onended = done;
    player.onerror = done;
    current = {
      stop: () => {
        player.pause();
        done();
      },
    };
    await player.play();
    return "server";
  } catch (error) {
    if (error instanceof ApiError && error.code !== "tts_unavailable") {
      setSpeaking(null);
      throw error;
    }
    if (deviceVoice(id, text)) return "device";
    setSpeaking(null);
    return "none";
  }
}

const AUTO_KEY = "moloko.voice.autoRead";

/** "Voice conversation": answers to spoken questions are read aloud (per device). */
export function autoReadEnabled(): boolean {
  try {
    return window.localStorage.getItem(AUTO_KEY) !== "false";
  } catch {
    return true;
  }
}

export function setAutoRead(on: boolean) {
  try {
    window.localStorage.setItem(AUTO_KEY, on ? "true" : "false");
  } catch {
    /* private mode */
  }
}
