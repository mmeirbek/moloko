/*
 * Voice mode (Sprint 21): is the owner speaking? An energy detector over short frames of the
 * microphone signal (design: docs/superpowers/specs/2026-12-03-hands-free-voice-design.md).
 *
 * - The noise floor is the quietest frame of the last few seconds ("minimum statistics"): speech
 *   has gaps between syllables, steady noise (a fan, a street) does not, so a steady noise soon
 *   becomes the floor and stops counting as speech.
 * - Speech starts after `onsetMs` above max(minLevel, floor × ratio); short clicks never get there.
 * - It ends after `silenceMs` below 60 % of that threshold (hysteresis, so word gaps do not end it).
 * - After `pauseMs` of that silence it reports a "pause" (the phrase may be over: voice mode
 *   transcribes it ahead and may end the turn there, `endNow`); speech after a pause is "resume".
 * - "guarded" (moloko is talking, the microphone hears some of it despite echo cancellation): the
 *   threshold is 2.5× higher and the onset longer, so only a real voice interrupts.
 * Speech that ends before `minSpeechMs` is reported as a misfire.
 */

export type VadOptions = {
  silenceMs: number;
  /** Silence after which a "pause" is reported (0 = never). */
  pauseMs?: number;
  onsetMs?: number;
  guardedOnsetMs?: number;
  minSpeechMs?: number;
  minLevel?: number;
  ratio?: number;
  guardedBoost?: number;
  /** How far back the noise floor looks. */
  floorWindowMs?: number;
};

export type VadEvent = "speechStart" | "speechEnd" | "misfire" | "pause" | "resume" | null;

/** Root mean square of one frame of samples (-1…1). */
export function rms(samples: Float32Array): number {
  let sum = 0;
  for (const s of samples) sum += s * s;
  return samples.length ? Math.sqrt(sum / samples.length) : 0;
}

export class EnergyVad {
  private recent: number[] = []; // levels of the last `floorWindowMs`
  private above = 0; // ms above the threshold, before speech starts
  private quiet = 0; // ms of silence during speech
  private voiced = 0; // ms of speech in this utterance
  private speaking = false;
  private readonly o: Required<VadOptions>;

  constructor(options: VadOptions) {
    this.o = {
      pauseMs: 0,
      onsetMs: 160,
      guardedOnsetMs: 220,
      minSpeechMs: 250,
      minLevel: 0.012,
      ratio: 3,
      guardedBoost: 2.5,
      floorWindowMs: 3000,
      ...options,
    };
  }

  private floor(level: number, ms: number): number {
    this.recent.push(level);
    const keep = Math.max(1, Math.round(this.o.floorWindowMs / ms));
    if (this.recent.length > keep) this.recent.splice(0, this.recent.length - keep);
    // Not enough history yet (just opened): trust the fixed minimum instead.
    if (this.recent.length < keep / 3) return 0;
    return Math.min(...this.recent);
  }

  get inSpeech(): boolean {
    return this.speaking;
  }

  get silenceMs(): number {
    return this.o.silenceMs;
  }

  setSilence(ms: number, pauseMs = this.o.pauseMs) {
    this.o.silenceMs = ms;
    this.o.pauseMs = pauseMs;
  }

  /** Forget the current utterance (e.g. after the conversation was paused). */
  reset() {
    this.speaking = false;
    this.above = this.quiet = this.voiced = 0;
  }

  /** Silence so far in the current utterance (ms). */
  get quietMs(): number {
    return this.speaking ? this.quiet : 0;
  }

  /** End the current utterance now (the phrase sounded finished at a pause). */
  endNow(): VadEvent {
    if (!this.speaking) return null;
    const enough = this.voiced >= this.o.minSpeechMs;
    this.reset();
    return enough ? "speechEnd" : "misfire";
  }

  /** One frame: its level (rms) and its length in ms. */
  process(level: number, ms: number, guarded = false): VadEvent {
    const floor = this.floor(level, ms);
    const start = Math.max(this.o.minLevel, floor * this.o.ratio) * (guarded ? this.o.guardedBoost : 1);
    if (!this.speaking) {
      if (level >= start) {
        this.above += ms;
        if (this.above >= (guarded ? this.o.guardedOnsetMs : this.o.onsetMs)) {
          this.speaking = true;
          this.voiced = this.above;
          this.quiet = 0;
          this.above = 0;
          return "speechStart";
        }
      } else {
        this.above = 0;
      }
      return null;
    }
    if (level >= start * 0.6) {
      const paused = this.o.pauseMs > 0 && this.quiet >= this.o.pauseMs;
      this.quiet = 0;
      this.voiced += ms;
      return paused ? "resume" : null;
    }
    const before = this.quiet;
    this.quiet += ms;
    if (this.quiet < this.o.silenceMs) {
      const pause = this.o.pauseMs;
      return pause > 0 && before < pause && this.quiet >= pause ? "pause" : null;
    }
    const enough = this.voiced >= this.o.minSpeechMs;
    this.reset();
    return enough ? "speechEnd" : "misfire";
  }
}
