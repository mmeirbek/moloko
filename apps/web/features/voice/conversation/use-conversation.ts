"use client";

import type { MessageOut } from "@moloko/shared-types";
import { useCallback, useEffect, useRef, useState } from "react";

import { stopSpeaking } from "@/features/voice/read-aloud";
import { loadLang } from "@/features/voice/mic-button";
import { cancelMessage, transcribeAudio, warmVoice } from "@/lib/api/chat";
import { ApiError } from "@/lib/api/errors";
import { speakAudio } from "@/lib/api/voice";

import type { VoiceHooks } from "@/features/chat/use-chat-thread";
import { feedFelt } from "@/features/voice/orb/emotion-sentences";
import { normalizeEmotion, type Emotion, type EmotionMark } from "@/features/voice/orb/emotions";

import { VoiceAudio } from "./audio";
import { soundsFinished } from "./end-of-turn";
import { Nudges } from "./initiative";
import { SentenceSplitter } from "./sentences";
import { loadVoiceMode, type VoiceModeSettings } from "./settings";
import { SpeechQueue, type Clip } from "./speech-queue";
import { initialTurn, sensitivity, turn, type Effect, type Initiative, type TurnEvent, type TurnState } from "./turns";

/** Silence after which the phrase so far is transcribed ahead; it may end the turn (end-of-turn.ts). */
const PAUSE_MS = 300;
/** The answer's first word takes longer than this: «Сейчас…» (when the setting is on). */
const FILLER_AFTER_MS = 1200;

/**
 * End of the owner's speech → first sound of the answer, and where the time went (ms): the end
 * of the phrase being recognised as the end of the turn, speech-to-text left after it, the
 * model's first words, the first clause written, and its voice.
 */
export type Timings = { total: number; pause: number; stt: number; model: number; clause: number; voice: number };

type Thread = {
  messages: MessageOut[];
  send: (
    content: string,
    model: string | null,
    attachments?: string[],
    voice?: VoiceHooks,
  ) => Promise<boolean>;
  speakFirst: (kind: Initiative, model: string | null, voice: VoiceHooks) => Promise<boolean>;
};

const transcribe = (wav: Blob): Promise<string> => {
  const lang = loadLang();
  return transcribeAudio(wav, "voice.wav", lang === "auto" ? "" : lang).then(({ text }) => text);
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
  /** speechEnd: the voice stopped (0: moloko spoke first); detected: the turn ended; transcribed:
   * the question was sent; firstText / firstSentence: the answer's first words / first clause. */
  marks: { speechEnd: number; detected: number; transcribed: number; firstText: number; firstSentence: number };
};

/** A recorded utterance; `text`: its transcript, already asked for at a pause. */
type Utterance = { wav: Blob; endedAt: number; detected: number; text?: Promise<string> };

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
  fillerText,
}: {
  chatId: string;
  thread: Thread;
  model: string | null;
  /** Said instead of a code block. */
  codeNote: string;
  /** Said when the answer's first word is slow (the setting). */
  fillerText: string;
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
  const utterances = useRef(new Map<number, Utterance>());
  /** The transcript of the phrase so far, asked for at a pause; dropped when the owner goes on. */
  const ahead = useRef<Promise<string> | null>(null);
  const lastEnd = useRef<{ endedAt: number; detected: number }>({ endedAt: 0, detected: 0 });
  const settings = useRef<VoiceModeSettings | null>(null);
  const nudges = useRef<Nudges | null>(null);
  const typing = useRef(false);
  const filler = useRef<{ clip: Promise<Clip | null>; timer: ReturnType<typeof setTimeout> | null } | null>(null);
  const deviceOnly = useRef(false);
  const levelListener = useRef<((level: number) => void) | null>(null);
  const pendingNotice = useRef<string | undefined>(undefined);
  // The latest props for callbacks created once (the microphone outlives renders).
  const props = useRef({ thread, model, chatId, codeNote, fillerText });
  useEffect(() => {
    props.current = { thread, model, chatId, codeNote, fillerText };
  });
  const prefs = () => settings.current ?? loadVoiceMode();
  /** The device's voice-mode model: null = the server's fastest (CHAT_VOICE_MODEL). */
  const voiceModel = () => (prefs().model === "auto" ? null : prefs().model);
  const emotionsWanted = () => prefs().orb && prefs().emotionColors;

  const runEffect = useRef<(effect: Effect) => void>(() => {});
  const dispatch = useCallback((event: TurnEvent) => {
    const result = turn(stateRef.current, event);
    stateRef.current = result.state;
    setState(result.state);
    if (audio.current) audio.current.guarded = sensitivity(result.state.phase) === "guarded";
    if (event.type === "speechStart" || event.type === "typed") nudges.current?.ownerActed();
    for (const effect of result.effects) runEffect.current(effect);
    nudges.current?.changed();
  }, []);

  function stopFiller() {
    const f = filler.current;
    if (!f) return;
    if (f.timer) clearTimeout(f.timer);
    f.timer = null;
    void f.clip.then((clip) => clip?.stop());
  }

  function newAnswer(endedAt: number, detected = endedAt) {
    answer.current = {
      userId: null,
      id: null,
      fed: 0,
      finished: false,
      splitter: new SentenceSplitter({ codeNote: props.current.codeNote }),
      emotions: [],
      marks: { speechEnd: endedAt, detected, transcribed: 0, firstText: 0, firstSentence: 0 },
    };
  }

  function run(effect: Effect) {
    switch (effect.type) {
      case "stopSpeech":
        stopFiller();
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
        lastEnd.current = { endedAt: utterance.endedAt, detected: utterance.detected };
        // Asked for at the pause already (the silence after it adds nothing): no second upload.
        (utterance.text?.catch(() => transcribe(utterance.wav)) ?? transcribe(utterance.wav))
          .then((text) => dispatch({ type: "transcribed", seq: effect.seq, text }))
          .catch((e: unknown) => {
            console.warn("voice mode: transcription failed", e);
            dispatch({ type: "transcribeFailed", seq: effect.seq, notice: "sttFailed" });
          });
        return;
      }
      case "send": {
        setHeard(effect.text);
        newAnswer(lastEnd.current.endedAt, lastEnd.current.detected);
        const mine = answer.current!;
        mine.marks.transcribed = performance.now();
        const f = filler.current;
        if (f) {
          if (f.timer) clearTimeout(f.timer);
          f.timer = setTimeout(() => {
            f.timer = null;
            if (answer.current === mine && !mine.marks.firstSentence) void f.clip.then((clip) => clip?.play());
          }, FILLER_AFTER_MS);
        }
        void props.current.thread
          .send(effect.text, voiceModel(), [], {
            onAccepted: (user, assistant) => {
              mine.userId = user?.id ?? null;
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
      case "speakFirst": {
        newAnswer(0); // no question: no timings
        const mine = answer.current!;
        void props.current.thread
          .speakFirst(effect.kind, voiceModel(), {
            onAccepted: (_, assistant) => {
              mine.id = assistant?.id ?? null;
            },
            onEmotion: emotionsWanted()
              ? ({ at, emotion }) => mine.emotions.push({ at, emotion: normalizeEmotion(emotion) })
              : undefined,
          })
          .then((accepted) => {
            if (!accepted && answer.current === mine) {
              answer.current = null;
              dispatch({ type: "answerDone" }); // quietly: moloko simply did not speak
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
      const s = prefs();
      if (s.voice === "device" || deviceOnly.current) return sound.deviceClip(text, s.deviceVoice);
      try {
        const { audio: mp3 } = await speakAudio({ text, chat_id: props.current.chatId }, signal);
        return await sound.mp3Clip(mp3);
      } catch (error) {
        if (signal.aborted) throw error;
        // No speech service (409): the device speaks for the rest of the conversation.
        if (error instanceof ApiError && error.code === "tts_unavailable") deviceOnly.current = true;
        else console.warn("voice mode: server voice failed, using the device's", error);
        return sound.deviceClip(text, s.deviceVoice);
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
      if (text && !current.marks.firstText) current.marks.firstText = performance.now();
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
    () => {
      if (audio.current) return;
      stopSpeaking(); // the chat's «read aloud», if it was talking
      deviceOnly.current = false;
      setHeard("");
      setTimings(null);
      const s = loadVoiceMode();
      settings.current = s;
      // Created inside the tap: iOS lets this context and the device voice make sound.
      const sound = new VoiceAudio(
        {
          onSpeechStart: () => {
            ahead.current = null;
            dispatch({ type: "speechStart" });
          },
          onPause: (wav) => {
            if (!prefs().smartEnd) return;
            const mine = transcribe(wav);
            ahead.current = mine;
            mine
              .then((text) => {
                // Still the same pause and the phrase sounds finished: the turn ends here.
                if (ahead.current === mine && stateRef.current.phase === "hearing" && soundsFinished(text)) audio.current?.endUtterance();
              })
              .catch(() => {
                if (ahead.current === mine) ahead.current = null;
              });
          },
          onResume: () => {
            ahead.current = null;
          },
          onSpeechEnd: (wav, endedAt) => {
            const text = ahead.current ?? undefined;
            ahead.current = null;
            utterances.current.set(stateRef.current.seq, { wav, endedAt, detected: performance.now(), text });
            dispatch({ type: "speechEnd" });
          },
          onMisfire: () => {
            ahead.current = null;
            dispatch({ type: "misfire" });
          },
          onLevel: (level) => levelListener.current?.(level),
          onInterrupted: () => dispatch({ type: "interrupted", notice: "interrupted" }),
        },
        s.silenceMs,
        s.smartEnd ? PAUSE_MS : 0,
      );
      audio.current = sound;
      queue.current = new SpeechQueue(synthesize, {
        onFirstAudio: () => {
          stopFiller();
          dispatch({ type: "audioStarted" });
          const m = answer.current?.marks;
          if (!m?.speechEnd) return;
          const now = performance.now();
          const text = m.firstText || now;
          const clause = m.firstSentence || now;
          const t: Timings = {
            total: now - m.speechEnd,
            pause: m.detected - m.speechEnd,
            stt: m.transcribed - m.detected,
            model: text - m.transcribed,
            clause: clause - text,
            voice: now - clause,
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
          nudges.current?.spoke();
        },
      });
      nudges.current = new Nudges(
        () => prefs(),
        () => ({
          phase: stateRef.current.phase,
          muted: audio.current?.isMuted ?? false,
          typing: typing.current,
          hidden: document.visibilityState !== "visible",
        }),
        () => dispatch({ type: "initiate", kind: "nudge" }),
      );
      filler.current = s.filler ? { clip: synthesize(props.current.fillerText, new AbortController().signal), timer: null } : null;
      dispatch({ type: "open" });
      // The model gets ready while the microphone opens (Claude Code: a process started ahead).
      if (props.current.chatId) void warmVoice(props.current.chatId, voiceModel()).catch(() => undefined);
      sound
        .startMic()
        .then(() => {
          void sound.keepAwake();
          if (sound.ctx.state !== "running") return dispatch({ type: "interrupted", notice: "tapToStart" });
          if (s.greet) dispatch({ type: "initiate", kind: "greet" });
        })
        .catch(() => dispatch({ type: "interrupted", notice: "micDenied" }));
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [dispatch, synthesize],
  );

  const close = useCallback(() => {
    setMutedState(false);
    nudges.current?.cancel();
    nudges.current = null;
    stopFiller();
    filler.current = null;
    ahead.current = null;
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
      nudges.current?.changed();
      if (on && stateRef.current.phase === "hearing") dispatch({ type: "misfire" });
    },
    [dispatch],
  );

  /** A question typed in the voice screen: sent in the same conversation, answered aloud. */
  const say = useCallback(
    async (text: string) => {
      if (stateRef.current.phase === "paused") await resume(); // the send is a tap: sound may come back
      const now = performance.now();
      lastEnd.current = { endedAt: now, detected: now };
      dispatch({ type: "typed", text });
    },
    [dispatch, resume],
  );

  // The screen comes back on: the wake lock was dropped while hidden. Hidden: no follow-ups.
  useEffect(() => {
    const onShow = () => {
      nudges.current?.changed();
      if (document.visibilityState === "visible") void audio.current?.keepAwake();
    };
    document.addEventListener("visibilitychange", onShow);
    return () => document.removeEventListener("visibilitychange", onShow);
  }, []);

  // Leaving the chat closes the microphone.
  useEffect(() => () => close(), [close]);

  /** The settings sheet was closed: read this device's voice mode settings again. */
  const reloadSettings = useCallback(() => {
    const s = loadVoiceMode();
    settings.current = s;
    audio.current?.setSilence(s.silenceMs, s.smartEnd ? PAUSE_MS : 0);
    nudges.current?.changed();
  }, []);
  /** The owner is typing in «Спросить…»: moloko does not start talking meanwhile. */
  const setTyping = useCallback((on: boolean) => {
    typing.current = on;
    nudges.current?.changed();
  }, []);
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
    reloadSettings,
    setTyping,
    onLevel,
    speechLevel,
  };
}
