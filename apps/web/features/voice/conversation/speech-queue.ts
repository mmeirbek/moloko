/*
 * Voice mode (Sprint 21): sentences in, speech out, in order. While one sentence plays the next
 * one or two are already being synthesised, so there is no gap between them. `cancel()` stops the
 * sound at once, aborts the synthesis requests and drops everything queued; results that arrive
 * later belong to an old generation and are thrown away.
 */

/** One synthesised sentence, ready to play. */
export interface Clip {
  /** Plays it; resolves when it has ended or was stopped. */
  play(): Promise<void>;
  stop(): void;
}

/** Turn a sentence into a clip (server voice, or the device's own). Rejects on abort. */
export type Synthesize = (text: string, signal: AbortSignal) => Promise<Clip | null>;

export type QueueHooks = {
  /** The first sentence of this answer started to sound. */
  onFirstAudio?: () => void;
  /** `end()` was called and everything has been spoken. */
  onDrained?: () => void;
};

const LOOKAHEAD = 2;

/** A sentence and what to do when it starts to sound (the orb takes its colour). */
type Item = { text: string; onStart?: () => void };

export class SpeechQueue {
  private waiting: Item[] = [];
  private ready: { clip: Promise<Clip | null>; onStart?: () => void }[] = [];
  private current: Clip | null = null;
  private playing = false;
  private awaiting = false; // the next clip is still being synthesised
  private ended = false;
  private started = false;
  private generation = 0;
  private abort = new AbortController();

  constructor(
    private readonly synthesize: Synthesize,
    private readonly hooks: QueueHooks = {},
  ) {}

  /** Anything queued, being synthesised or playing. */
  get busy(): boolean {
    return this.playing || this.waiting.length > 0 || this.ready.length > 0;
  }

  push(sentence: string, onStart?: () => void) {
    this.waiting.push({ text: sentence, onStart });
    this.pump();
  }

  /** No more sentences for this answer: report `onDrained` once all are spoken. */
  end() {
    this.ended = true;
    this.pump();
  }

  /** Stop now and forget everything; the queue is ready for a new answer. */
  cancel() {
    this.generation++;
    this.abort.abort();
    this.abort = new AbortController();
    this.current?.stop();
    this.current = null;
    this.waiting = [];
    this.ready = [];
    this.playing = false;
    this.awaiting = false;
    this.ended = false;
    this.started = false;
  }

  private pump() {
    while (this.ready.length + (this.awaiting ? 1 : 0) < LOOKAHEAD && this.waiting.length > 0) {
      const { text, onStart } = this.waiting.shift()!;
      this.ready.push({ clip: this.synthesize(text, this.abort.signal).catch(() => null), onStart });
    }
    if (!this.playing) void this.playNext();
  }

  private async playNext() {
    const next = this.ready.shift();
    if (!next) {
      if (this.ended && this.waiting.length === 0) {
        this.ended = false;
        this.started = false;
        this.hooks.onDrained?.();
      }
      return;
    }
    const generation = this.generation;
    this.playing = true;
    this.awaiting = true;
    this.pump(); // keep synthesising ahead
    const clip = await next.clip;
    if (generation !== this.generation) {
      clip?.stop();
      return;
    }
    this.awaiting = false;
    this.pump(); // this one starts playing: the one after it can be synthesised
    if (clip) {
      this.current = clip;
      if (!this.started) {
        this.started = true;
        this.hooks.onFirstAudio?.();
      }
      next.onStart?.();
      await clip.play();
      if (generation !== this.generation) return;
      this.current = null;
    }
    this.playing = false;
    void this.playNext();
  }
}
