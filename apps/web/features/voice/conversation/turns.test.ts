import { describe, expect, it } from "vitest";

import { initialTurn, sensitivity, turn, type Effect, type TurnEvent, type TurnState } from "./turns";

/** Run events from the start; collect every effect. */
function run(...events: TurnEvent[]): { state: TurnState; effects: Effect[] } {
  let state = initialTurn;
  const effects: Effect[] = [];
  for (const event of events) {
    const result = turn(state, event);
    state = result.state;
    effects.push(...result.effects);
  }
  return { state, effects };
}

describe("voice turns", () => {
  it("runs a whole turn: listening → hearing → transcribing → thinking → speaking → listening", () => {
    let r = run({ type: "open" });
    expect(r.state.phase).toBe("listening");
    r = run({ type: "open" }, { type: "speechStart" });
    expect(r.state.phase).toBe("hearing");
    r = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" });
    expect(r.state.phase).toBe("transcribing");
    expect(r.effects).toEqual([{ type: "transcribe", seq: 0 }]);
    r = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" }, { type: "transcribed", seq: 0, text: "Привет" });
    expect(r.state.phase).toBe("thinking");
    expect(r.effects.at(-1)).toEqual({ type: "send", text: "Привет" });
    r = run(
      { type: "open" },
      { type: "speechStart" },
      { type: "speechEnd" },
      { type: "transcribed", seq: 0, text: "Привет" },
      { type: "audioStarted" },
    );
    expect(r.state.phase).toBe("speaking");
    expect(sensitivity(r.state.phase)).toBe("guarded");
    r = run(
      { type: "open" },
      { type: "speechStart" },
      { type: "speechEnd" },
      { type: "transcribed", seq: 0, text: "Привет" },
      { type: "audioStarted" },
      { type: "answerDone" },
    );
    expect(r.state.phase).toBe("listening");
    expect(sensitivity(r.state.phase)).toBe("normal");
  });

  it("barge-in while speaking stops the voice, cancels the answer and listens", () => {
    const r = run(
      { type: "open" },
      { type: "speechStart" },
      { type: "speechEnd" },
      { type: "transcribed", seq: 0, text: "Расскажи" },
      { type: "audioStarted" },
      { type: "speechStart" },
    );
    expect(r.state.phase).toBe("hearing");
    expect(r.effects.slice(-2)).toEqual([{ type: "stopSpeech" }, { type: "cancelAnswer" }]);
    // …and the next utterance is a new question.
    const ended = turn(r.state, { type: "speechEnd" });
    expect(ended.effects).toEqual([{ type: "transcribe", seq: 1 }]);
    const next = turn(ended.state, { type: "transcribed", seq: 1, text: "Стоп" });
    expect(next.state.phase).toBe("thinking");
    expect(next.effects).toEqual([{ type: "send", text: "Стоп" }]);
  });

  it("barge-in while thinking cancels the answer too", () => {
    const r = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" }, { type: "transcribed", seq: 0, text: "a" }, { type: "speechStart" });
    expect(r.effects.slice(-2)).toEqual([{ type: "stopSpeech" }, { type: "cancelAnswer" }]);
    // A late "done" of the cancelled answer does not end the new turn.
    expect(turn(r.state, { type: "answerDone" }).state.phase).toBe("hearing");
  });

  it("joins an utterance said during transcription, in order, into one message", () => {
    const r = run(
      { type: "open" },
      { type: "speechStart" },
      { type: "speechEnd" }, // seq 0
      { type: "speechStart" }, // the owner goes on after a pause
      { type: "speechEnd" }, // seq 1
      { type: "transcribed", seq: 1, text: "в семь вечера" }, // out of order
    );
    expect(r.effects.filter((e) => e.type === "send")).toEqual([]);
    const done = turn(r.state, { type: "transcribed", seq: 0, text: "Напомни позвонить маме" });
    expect(done.effects).toEqual([{ type: "send", text: "Напомни позвонить маме в семь вечера" }]);
  });

  it("ignores short noises and empty transcripts", () => {
    expect(run({ type: "open" }, { type: "speechStart" }, { type: "misfire" }).state.phase).toBe("listening");
    const r = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" }, { type: "transcribed", seq: 0, text: "  " });
    expect(r.state.phase).toBe("listening");
    expect(r.effects.some((e) => e.type === "send")).toBe(false);
  });

  it("a failed transcription says why and listens again", () => {
    const r = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" }, { type: "transcribeFailed", seq: 0, notice: "sttFailed" });
    expect(r.state).toMatchObject({ phase: "listening", notice: "sttFailed" });
  });

  it("an interruption pauses (voice stops, answer goes on), resume listens, close stops", () => {
    const speaking = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" }, { type: "transcribed", seq: 0, text: "a" }, { type: "audioStarted" });
    const paused = turn(speaking.state, { type: "interrupted", notice: "interrupted" });
    expect(paused.state).toMatchObject({ phase: "paused", notice: "interrupted" });
    expect(paused.effects).toEqual([{ type: "stopSpeech" }]);
    expect(turn(paused.state, { type: "speechStart" }).state.phase).toBe("paused");
    expect(turn(paused.state, { type: "resume" }).state.phase).toBe("listening");
    const closed = turn(speaking.state, { type: "close" });
    expect(closed.state.phase).toBe("off");
    expect(closed.effects).toEqual([{ type: "stopSpeech" }]);
    // A transcript that comes back after closing is dropped.
    expect(turn(closed.state, { type: "transcribed", seq: 0, text: "late" }).effects).toEqual([]);
  });

  it("a typed question is sent like a spoken one; over an answer it interrupts it", () => {
    const listening = run({ type: "open" });
    const typed = turn(listening.state, { type: "typed", text: "  Какая погода?  " });
    expect(typed.state.phase).toBe("thinking");
    expect(typed.effects).toEqual([{ type: "send", text: "Какая погода?" }]);
    const speaking = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" }, { type: "transcribed", seq: 0, text: "a" }, { type: "audioStarted" });
    expect(turn(speaking.state, { type: "typed", text: "стоп, другое" }).effects).toEqual([
      { type: "stopSpeech" },
      { type: "cancelAnswer" },
      { type: "send", text: "стоп, другое" },
    ]);
    // A transcript still out is dropped: the typed text wins.
    const transcribing = run({ type: "open" }, { type: "speechStart" }, { type: "speechEnd" });
    const t2 = turn(transcribing.state, { type: "typed", text: "текст" });
    expect(t2.state.inflight).toBe(0);
    expect(turn(t2.state, { type: "transcribed", seq: 0, text: "late" }).effects).toEqual([]);
    // Nothing to send, or voice mode is off: nothing happens.
    expect(turn(listening.state, { type: "typed", text: "   " }).effects).toEqual([]);
    expect(turn(initialTurn, { type: "typed", text: "a" }).state.phase).toBe("off");
  });

  it("lets moloko speak first only into a silence, and the owner can interrupt it", () => {
    let r = run({ type: "open" }, { type: "initiate", kind: "greet" });
    expect(r.state.phase).toBe("thinking");
    expect(r.effects).toEqual([{ type: "speakFirst", kind: "greet" }]);
    // not over the owner, a transcript on its way, an answer, or a paused conversation
    for (const before of [
      [{ type: "speechStart" }],
      [{ type: "speechStart" }, { type: "speechEnd" }],
      [{ type: "typed", text: "Привет" }],
      [{ type: "interrupted", notice: "interrupted" }],
    ] as TurnEvent[][]) {
      r = run({ type: "open" }, ...before, { type: "initiate", kind: "nudge" });
      expect(r.effects.some((e) => e.type === "speakFirst")).toBe(false);
    }
    r = run({ type: "open" }, { type: "initiate", kind: "nudge" }, { type: "speechStart" });
    expect(r.state.phase).toBe("hearing");
    expect(r.effects.slice(-2)).toEqual([{ type: "stopSpeech" }, { type: "cancelAnswer" }]);
  });
});
