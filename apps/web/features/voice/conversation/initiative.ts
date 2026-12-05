/*
 * Voice mode: when moloko speaks without being asked. After moloko has spoken (an answer, a
 * greeting, a follow-up) and the owner stays silent for `nudgeSeconds`, moloko says one short
 * follow-up — at most `nudgeMax` in a row; then it stays quiet until the owner speaks or types.
 * It never starts while the owner is talking or typing, while the microphone is muted, the
 * conversation is paused (a call) or the tab is hidden: `quiet()` says whether it may.
 */

import type { Phase } from "./turns";

export type InitiativeSettings = { nudgeSeconds: number; nudgeMax: number };

export type Quiet = { phase: Phase; muted: boolean; typing: boolean; hidden: boolean };

/** moloko may take the turn: it is listening and the owner is not busy otherwise. */
export function mayInitiate(q: Quiet): boolean {
  return q.phase === "listening" && !q.muted && !q.typing && !q.hidden;
}

type Timers = { set: (fn: () => void, ms: number) => unknown; clear: (handle: unknown) => void };

const browserTimers: Timers = {
  set: (fn, ms) => setTimeout(fn, ms),
  clear: (handle) => clearTimeout(handle as ReturnType<typeof setTimeout>),
};

export class Nudges {
  private timer: unknown = null;
  /** Follow-ups since the owner last spoke or typed. */
  private inRow = 0;
  /** moloko has spoken since the owner last did: a follow-up may come. */
  private due = false;

  constructor(
    private readonly settings: () => InitiativeSettings,
    private readonly quiet: () => Quiet,
    private readonly nudge: () => void,
    private readonly timers: Timers = browserTimers,
  ) {}

  /** moloko finished speaking. */
  spoke() {
    this.due = true;
    this.arm();
  }

  /** The owner spoke or typed: the count starts again, nothing is pending. */
  ownerActed() {
    this.inRow = 0;
    this.due = false;
    this.cancel();
  }

  /** Something changed (phase, mute, typing, the tab): stop waiting, or wait again. */
  changed() {
    if (!mayInitiate(this.quiet())) this.cancel();
    else if (this.due && this.timer === null) this.arm();
  }

  cancel() {
    if (this.timer !== null) this.timers.clear(this.timer);
    this.timer = null;
  }

  private arm() {
    this.cancel();
    const { nudgeSeconds, nudgeMax } = this.settings();
    if (!nudgeSeconds || this.inRow >= nudgeMax || !mayInitiate(this.quiet())) return;
    this.timer = this.timers.set(() => {
      this.timer = null;
      if (!mayInitiate(this.quiet()) || this.inRow >= this.settings().nudgeMax) return;
      this.inRow++;
      this.due = false;
      this.nudge();
    }, nudgeSeconds * 1000);
  }
}
