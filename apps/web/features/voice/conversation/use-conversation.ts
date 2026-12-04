"use client";

import type { MessageOut } from "@moloko/shared-types";
import { useCallback, useEffect, useRef, useState } from "react";

import { stopSpeaking } from "@/features/voice/read-aloud";
import { loadLang } from "@/features/voice/mic-button";
import { cancelMessage, transcribeAudio } from "@/lib/api/chat";
import { ApiError } from "@/lib/api/errors";
import { speakAudio } from "@/lib/api/voice";

import type { VoiceHooks } from "@/features/chat/use-chat-thread";
import { feedFelt } from "@/features/voice/orb/emotion-sentences";
import { normalizeEmotion, type Emotion, type EmotionMark } from "@/features/voice/orb/emotions";

import { VoiceAudio } from "./audio";
import { SentenceSplitter } from "./sentences";
import { loadVoiceMode } from "./settings";

const emotionsWanted = () => {
  const s = loadVoiceMode();
  return s.orb && s.emotionColors;
};
import { SpeechQueue, type Clip } from "./speech-queue";
import { initialTurn, sensitivity, turn, type Effect, type TurnEvent, type TurnState } from "./turns";

/** End of the owner's speech → first word of the answer, and where the time went (ms). */
export type Timings = { total: number; stt: number; model: number; voice: number };

type Thread = {
  messages: MessageOut[];
  send: (
    content: string,
    model: string | null,
    attachments?: string[],
    voice?: VoiceHooks,
  ) => Promise<boolean>;
};

/** The answer being spoken: which message, how much of it went to the splitter, the clock. */
type Answer = {
  userId: string | null;
  id: string | null;
  fed: number;
  finished: boolean;
  splitter: SentenceSplitter;
  /** Where each feeling starts in the answer (issue #104). */
  emotions: EmotionMark[];
  marks: { speechEnd: number; transcribed: number; firstSentence: number };
};

/**
 * Voice mode (Sprint 21) for one chat: microphone → speech-to-text → a normal chat message →
 * the streamed answer read sentence by sentence; the owner can interrupt at any time. The chat
 * itself (messages, cancel) stays the source of truth; this hook only listens and speaks.
 */
export function useConversation({
  chatId,
  thread,
  model,
  codeNote,
}: {
  chatId: string;
  thread: Thread;
  model: string | null;
  /** Said instead of a code block. */
  codeNote: string;
}) {
  const [state, setState] = useState<TurnState>(initialTurn);
  const [heard, setHeard] = useState("");
  const [timings, setTimings] = useState<Timings | null>(null);
  /** The feeling of the sentence being spoken now (the orb's colour). */
  const [emotion, setEmotion] = useState<Emotion>("neutral");
  /** The owner's mute button: moloko still talks, the microphone does not listen. */
  const [muted, setMutedState] = useState(false);
  const stateRef = useRef<TurnState>(initialTurn);
  const audio = useRef<VoiceAudio | null>(null);
  const queue = useRef<SpeechQueue | null>(null);
  const answer = useRef<Answer | null>(null);
  const utterances = useRef(new Map<number, { wav: Blob; endedAt: number }>());
  const lastEnd = useRef(0);
  const deviceOnly = useRef(false);
  const levelListener = useRef<((level: number) => void) | null>(null);
  const pendingNotice = useRef<string | undefined>(undefined);
  // The latest props for callbacks created once (the microphone outlives renders).
  const props = useRef({ thread, model, chatId, codeNote });
  useEffect(() => {
    props.current = { thread, model, chatId, codeNote };
  });

  const runEffect = useRef<(effect: Effect) => void>(() => {});
  const dispatch = useCallback((event: TurnEvent) => {
    const result = turn(stateRef.current, event);
    stateRef.current = result.state;
    setState(result.state);
    if (audio.current) audio.current.guarded = sensitivity(result.state.phase) === "guarded";
    for (const effect of result.effects) runEffect.current(effect);
  }, []);

  function newAnswer(endedAt: number) {
    answer.current = {
      userId: null,
      id: null,
      fed: 0,
      finished: false,
      splitter: new SentenceSplitter({ codeNote: props.current.codeNote }),
      emotions: [],
      marks: { speechEnd: endedAt, transcribed: 0, firstSentence: 0 },
    };
  }

  function run(effect: Effect) {
    switch (effect.type) {
      case "stopSpeech":
        queue.current?.cancel();
        return;
      case "cancelAnswer": {
        const current = answer.current;
        answer.current = null; // stop following it; its text stays in the chat
        const msg = current?.id ? props.current.thread.messages.find((m) => m.id === current.id) : undefined;
        if (msg?.status === "streaming") void cancelMessage(props.current.chatId, msg.id).catch(() => undefined);
        return;
      }
      case "transcribe": {
        const utterance = utterances.current.get(effect.seq);
        utterances.current.delete(effect.seq);
        if (!utterance) return dispatch({ type: "transcribed", seq: effect.seq, text: "" });
        lastEnd.current = utterance.endedAt;
        const lang = loadLang();
        transcribeAudio(utterance.wav, "voice.wav", lang === "auto" ? "" : lang)
          .then(({ text }) => dispatch({ type: "transcribed", seq: effect.seq, text }))
          .catch((e: unknown) => {
            console.warn("voice mode: transcription failed", e);
            dispatch({ type: "transcribeFailed", seq: effect.seq, notice: "sttFailed" });
          });
        return;
      }
      case "send": {
        setHeard(effect.text);
        newAnswer(lastEnd.current);
        const mine = answer.current!;
        mine.marks.transcribed = performance.now();
        void props.current.thread
          .send(effect.text, props.current.model, [], {
            onAccepted: (user, assistant) => {
              mine.userId = user.id;
              mine.id = assistant?.id ?? null;
            },
            // Asked only when the orb shows colours: otherwise the model is not told to mark them.
            onEmotion: emotionsWanted()
              ? ({ at, emotion }) => mine.emotions.push({ at, emotion: normalizeEmotion(emotion) })
              : undefined,
          })
          .then((accepted) => {
            if (!accepted && answer.current === mine) {
              answer.current = null;
              dispatch({ type: "answerDone", notice: "sendFailed" });
            }
          });
        return;
      }
    }
  }

  useEffect(() => {
    runEffect.current = run;
  });

  /** One sentence → a clip: the server's voice for the role, else the device's own. */
  const synthesize = useCallback(
    async (text: string, signal: AbortSignal): Promise<Clip | null> => {
      const sound = audio.current;
      if (!sound) return null;
      const settings = loadVoiceMode();
      if (settings.voice === "device" || deviceOnly.current) return sound.deviceClip(text, settings.deviceVoice);
      try {
        const { audio: mp3 } = await speakAudio({ text, chat_id: props.current.chatId }, signal);
        return await sound.mp3Clip(mp3);
      } catch (error) {
        if (signal.aborted) throw error;
        // No speech service (409): the device speaks for the rest of the conversation.
        if (error instanceof ApiError && error.code === "tts_unavailable") deviceOnly.current = true;
        else console.warn("voice mode: server voice failed, using the device's", error);
        return sound.deviceClip(text, settings.deviceVoice);
      }
    },
    [],
  );

  // Follow the answer in the chat store: new text → sentences → the queue.
  useEffect(() => {
    const current = answer.current;
    const q = queue.current;
    if (!current || !q || current.finished) return;
    const messages = thread.messages;
    if (!current.id && current.userId) {
      // Sent while another answer was being written: ours comes right after our question.
      const at = messages.findIndex((m) => m.id === current.userId);
      const next = at >= 0 ? messages.slice(at + 1).find((m) => m.role === "assistant") : undefined;
      if (next) current.id = next.id;
    }
    if (!current.id) return;
    const msg = messages.find((m) => m.id === current.id);
    const push = (final: boolean) => {
      const text = msg?.content ?? "";
      const sentences = feedFelt(current.splitter, text, Math.min(current.fed, text.length), current.emotions, final);
      current.fed = text.length;
      if (sentences.length && !current.marks.firstSentence) current.marks.firstSentence = performance.now();
      for (const s of sentences) q.push(s.text, () => setEmotion(s.emotion));
    };
    if (msg) {
      if (msg.content.length > current.fed) push(false);
      if (msg.status === "streaming" || msg.status === "queued") return;
    }
    // Finished (completed, failed, cancelled) or gone (handed to the agents).
    push(true);
    current.finished = true;
    pendingNotice.current = !msg ? "handedOff" : msg.status === "failed" ? "answerFailed" : undefined;
    q.end();
  }, [thread.messages]);

  const open = useCallback(
    (silenceMs: number) => {
      if (audio.current) return;
      stopSpeaking(); // the chat's «read aloud», if it was talking
      deviceOnly.current = false;
      setHeard("");
      setTimings(null);
      // Created inside the tap: iOS lets this context and the device voice make sound.
      const sound = new VoiceAudio(
        {
          onSpeechStart: () => dispatch({ type: "speechStart" }),
          onSpeechEnd: (wav, endedAt) => {
            utterances.current.set(stateRef.current.seq, { wav, endedAt });
            dispatch({ type: "speechEnd" });
          },
          onMisfire: () => dispatch({ type: "misfire" }),
          onLevel: (level) => levelListener.current?.(level),
          onInterrupted: () => dispatch({ type: "interrupted", notice: "interrupted" }),
        },
        silenceMs,
      );
      audio.current = sound;
      queue.current = new SpeechQueue(synthesize, {
        onFirstAudio: () => {
          dispatch({ type: "audioStarted" });
          const m = answer.current?.marks;
          if (!m?.speechEnd) return;
          const now = performance.now();
          const t: Timings = {
            total: now - m.speechEnd,
            stt: m.transcribed - m.speechEnd,
            model: (m.firstSentence || now) - m.transcribed,
            voice: now - (m.firstSentence || now),
          };
          setTimings(t);
          console.info("voice mode: end of speech → first word", Math.round(t.total), "ms", t);
        },
        onDrained: () => {
          setEmotion("neutral");
          const notice = pendingNotice.current;
          pendingNotice.current = undefined;
          answer.current = null;
          dispatch({ type: "answerDone", notice });
        },
      });
      dispatch({ type: "open" });
      sound
        .startMic()
        .then(() => {
          void sound.keepAwake();
          if (sound.ctx.state !== "running") dispatch({ type: "interrupted", notice: "tapToStart" });
        })
        .catch(() => dispatch({ type: "interrupted", notice: "micDenied" }));
    },
    [dispatch, synthesize],
  );

  const close = useCallback(() => {
    setMutedState(false);
    dispatch({ type: "close" });
    audio.current?.close();
    audio.current = null;
    queue.current = null;
    answer.current = null;
    utterances.current.clear();
  }, [dispatch]);

  /** From a tap, after an interruption: sound and microphone back on, listen. */
  const resume = useCallback(async () => {
    const sound = audio.current;
    if (!sound) return;
    try {
      await sound.resume();
      void sound.keepAwake();
      dispatch({ type: "resume" });
    } catch {
      dispatch({ type: "interrupted", notice: "micDenied" });
    }
  }, [dispatch]);

  /** Mute or unmute the microphone; a phrase being heard is dropped. */
  const setMuted = useCallback(
    (on: boolean) => {
      setMutedState(on);
      audio.current?.setMuted(on);
      if (on && stateRef.current.phase === "hearing") dispatch({ type: "misfire" });
    },
    [dispatch],
  );

  /** A question typed in the voice screen: sent in the same conversation, answered aloud. */
  const say = useCallback(
    async (text: string) => {
      if (stateRef.current.phase === "paused") await resume(); // the send is a tap: sound may come back
      lastEnd.current = performance.now();
      dispatch({ type: "typed", text });
    },
    [dispatch, resume],
  );

  // The screen comes back on: the wake lock was dropped while hidden.
  useEffect(() => {
    const onShow = () => document.visibilityState === "visible" && void audio.current?.keepAwake();
    document.addEventListener("visibilitychange", onShow);
    return () => document.removeEventListener("visibilitychange", onShow);
  }, []);

  // Leaving the chat closes the microphone.
  useEffect(() => () => close(), [close]);

  const setSilence = useCallback((ms: number) => audio.current?.setSilence(ms), []);
  const onLevel = useCallback((listener: ((level: number) => void) | null) => {
    levelListener.current = listener;
  }, []);

  /** moloko's voice level now, 0…1 (the orb reads it every frame while speaking). */
  const speechLevel = useCallback(() => audio.current?.outputLevel() ?? 0, []);

  return {
    state,
    heard,
    timings,
    // Only while moloko speaks: barge-in, a pause or the next question turn it grey again.
    emotion: state.phase === "speaking" ? emotion : ("neutral" as Emotion),
    open,
    close,
    resume,
    muted,
    setMuted,
    say,
    setSilence,
    onLevel,
    speechLevel,
  };
}
