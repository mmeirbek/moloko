/*
 * Voice mode (Sprint 21): who has the turn. A pure state machine — events in, the next state and
 * the side effects to run out — so the hook that drives the microphone and speakers stays thin
 * and the rules are tested without audio.
 *
 *   listening ─speech─▶ hearing ─silence─▶ transcribing ─text─▶ thinking ─first audio─▶ speaking
 *       ▲                  ▲                                         │                    │
 *       └──────────────────┴────────── barge-in (owner speaks) ──────┴────────────────────┘
 *
 * moloko may also take the turn itself while it is listening (`initiate`: a greeting, a follow-up
 * after a silence — initiative.ts); the owner interrupts it like any answer.
 *
 * An utterance heard while the previous one is still being transcribed is not a new question:
 * the owner paused mid-thought. Both texts are joined, in order, and sent as one message.
 */

export type Phase = "off" | "listening" | "hearing" | "transcribing" | "thinking" | "speaking" | "paused";

export type TurnState = {
  phase: Phase;
  /** Utterances sent to speech-to-text and not back yet. */
  inflight: number;
  /** Next utterance number (keeps the order when results come back out of order). */
  seq: number;
  /** Texts that came back, by utterance number, waiting to be sent as one message. */
  parts: Record<number, string>;
  /** Why the conversation is paused or what went wrong last (an i18n key). */
  notice: string | null;
};

export type TurnEvent =
  | { type: "open" }
  | { type: "speechStart" }
  | { type: "speechEnd" }
  /** The utterance was too short to be speech (a cough, a click): forget it. */
  | { type: "misfire" }
  | { type: "transcribed"; seq: number; text: string }
  | { type: "transcribeFailed"; seq: number; notice: string }
  | { type: "audioStarted" }
  /** The answer is complete and everything queued has been spoken (or it failed). */
  | { type: "answerDone"; notice?: string }
  /** iOS: a call, Siri, the screen locked; the microphone or speaker was taken away. */
  | { type: "interrupted"; notice: string }
  | { type: "resume" }
  /** The owner typed a question in the voice screen's «Ask…» line instead of saying it. */
  | { type: "typed"; text: string }
  /** moloko speaks first: a greeting when the conversation opens, or a follow-up. */
  | { type: "initiate"; kind: Initiative }
  | { type: "close" };

export type Initiative = "greet" | "nudge";

export type Effect =
  | { type: "stopSpeech" }
  | { type: "cancelAnswer" }
  | { type: "transcribe"; seq: number }
  | { type: "send"; text: string }
  | { type: "speakFirst"; kind: Initiative };

export const initialTurn: TurnState = { phase: "off", inflight: 0, seq: 0, parts: {}, notice: null };

type Result = { state: TurnState; effects: Effect[] };

const same = (state: TurnState): Result => ({ state, effects: [] });

/** All transcripts are back: send them as one message, or go on listening if nothing was said. */
function settle(state: TurnState): Result {
  if (state.inflight > 0 || state.phase !== "transcribing") return same(state);
  const text = Object.keys(state.parts)
    .map(Number)
    .sort((a, b) => a - b)
    .map((k) => state.parts[k]!.trim())
    .filter(Boolean)
    .join(" ");
  const base = { ...state, parts: {} };
  if (!text) return same({ ...base, phase: "listening" });
  return { state: { ...base, phase: "thinking", notice: null }, effects: [{ type: "send", text }] };
}

export function turn(state: TurnState, event: TurnEvent): Result {
  const { phase } = state;
  switch (event.type) {
    case "open":
      return same({ ...initialTurn, phase: "listening" });
    case "close":
      return { state: initialTurn, effects: [{ type: "stopSpeech" }] };
    case "interrupted":
      if (phase === "off") return same(state);
      // The answer goes on in the chat; only the voice stops. In-flight transcripts are dropped.
      return {
        state: { ...state, phase: "paused", inflight: 0, parts: {}, notice: event.notice },
        effects: [{ type: "stopSpeech" }],
      };
    case "resume":
      return phase === "paused" ? same({ ...state, phase: "listening", notice: null }) : same(state);
    case "speechStart":
      if (phase === "listening" || phase === "transcribing") return same({ ...state, phase: "hearing" });
      if (phase === "thinking" || phase === "speaking") {
        // Barge-in: stop talking, drop the rest of the answer, listen.
        return { state: { ...state, phase: "hearing", notice: null }, effects: [{ type: "stopSpeech" }, { type: "cancelAnswer" }] };
      }
      return same(state);
    case "speechEnd":
      if (phase !== "hearing") return same(state);
      return {
        state: { ...state, phase: "transcribing", inflight: state.inflight + 1, seq: state.seq + 1 },
        effects: [{ type: "transcribe", seq: state.seq }],
      };
    case "misfire":
      if (phase !== "hearing") return same(state);
      return state.inflight > 0 ? same({ ...state, phase: "transcribing" }) : same({ ...state, phase: "listening" });
    case "transcribed":
    case "transcribeFailed": {
      if (phase === "off" || phase === "paused" || state.inflight === 0) return same(state); // stale
      const text = event.type === "transcribed" ? event.text : "";
      const next = {
        ...state,
        inflight: state.inflight - 1,
        parts: { ...state.parts, [event.seq]: text },
        notice: event.type === "transcribeFailed" ? event.notice : state.notice,
      };
      return settle(next);
    }
    case "typed": {
      const text = event.text.trim();
      if (phase === "off" || !text) return same(state);
      // Like a barge-in: the answer being spoken stops; transcripts still out are dropped.
      const effects: Effect[] = phase === "thinking" || phase === "speaking" ? [{ type: "stopSpeech" }, { type: "cancelAnswer" }] : [];
      effects.push({ type: "send", text });
      return { state: { ...state, phase: "thinking", inflight: 0, parts: {}, notice: null }, effects };
    }
    case "initiate":
      // Only into a silence: never over the owner, a transcript on its way or an answer.
      if (phase !== "listening") return same(state);
      return { state: { ...state, phase: "thinking", notice: null }, effects: [{ type: "speakFirst", kind: event.kind }] };
    case "audioStarted":
      return phase === "thinking" ? same({ ...state, phase: "speaking" }) : same(state);
    case "answerDone":
      if (phase !== "thinking" && phase !== "speaking") return same(state);
      return same({ ...state, phase: "listening", notice: event.notice ?? null });
  }
}

/** While moloko talks the microphone hears it too: the detector asks for a clearly louder voice. */
export function sensitivity(phase: Phase): "normal" | "guarded" {
  return phase === "speaking" ? "guarded" : "normal";
}
