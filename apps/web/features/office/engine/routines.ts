/**
 * Plays a free agent's day (life.ts decides what, this makes it happen): walk there, do it for a
 * while, come back. Only for agents with nothing to do (idle, or just finished — after cheering);
 * a task cancels whatever they are doing (cancel()), and the scene walks them back to their desk.
 */
import * as Phaser from "phaser";

import type { Character } from "./character";
import { chatSpots, nextActivity, type Activity } from "./life";
import type { Spot } from "./map";

export interface RoutineHost {
  scene: Phaser.Scene;
  characters(): Iterable<Character>;
  walkTo(c: Character, spot: Spot): void;
  /** play one of the character's poses (its own sprite sheet), facing the viewer */
  play(c: Character, pose: string): void;
  /** back to its desk (the scene's normal routing) */
  goHome(c: Character): void;
}

/** Statuses that leave an agent free to get up. */
const FREE = new Set(["idle", "completed"]);
const SIP_AT_DESK_MS = 4500;
const CHEER_MS = 2600;

export class Routines {
  constructor(private readonly host: RoutineHost) {}

  private get time(): Phaser.Time.Clock {
    return this.host.scene.time;
  }

  isFree(c: Character): boolean {
    return c.cow === null && !c.leaving && c.desk !== null && FREE.has(c.agent.status);
  }

  /** At its desk with nothing to do: decide when it gets up next. */
  plan(c: Character): void {
    if (!this.isFree(c) || c.activity) return;
    this.clearTimer(c);
    if (c.carrying) {
      // back with a coffee: sip it at the desk first
      this.host.play(c, "sip");
      c.life = this.time.delayedCall(SIP_AT_DESK_MS, () => {
        c.life = null;
        c.carrying = false;
        this.host.goHome(c);
      });
      return;
    }
    const justDone = c.agent.status === "completed" && !c.cheered;
    const wait = justDone ? CHEER_MS : Phaser.Math.Between(7000, 20000);
    c.life = this.time.delayedCall(wait, () => {
      c.life = null;
      if (justDone) c.cheered = true;
      if (this.isFree(c) && !c.activity) this.start(c, justDone);
    });
  }

  private start(c: Character, coffeeFirst: boolean): void {
    const activity = coffeeFirst
      ? nextActivity(() => 0, { taken: this.taken(c), canChat: false })
      : nextActivity(Math.random, { taken: this.taken(c), canChat: this.chatPartner(c) !== null });
    if (!activity) return this.plan(c);
    if (activity.kind === "chat") return this.startChat(c, activity);
    c.activity = activity;
    if (activity.spot === null) return this.doIt(c);
    c.target = activity.spot;
    this.host.walkTo(c, activity.spot);
  }

  /** Called by the scene when a character stops walking. True = the routine took over. */
  arrived(c: Character): boolean {
    const a = c.activity;
    if (!a || !a.spot || c.cell.col !== a.spot.col || c.cell.row !== a.spot.row) return false;
    if (a.kind === "chat") {
      const other = c.partner ? this.find(c.partner) : null;
      this.host.play(c, "stand");
      if (other && other.path.length === 0 && other.activity?.kind === "chat") {
        this.doIt(c);
        this.doIt(other);
      }
      return true;
    }
    this.doIt(c);
    return true;
  }

  private doIt(c: Character): void {
    const a = c.activity!;
    const pose = a.spot?.facing === "up" && a.pose === "look" ? "look" : a.pose === "look" ? "stand" : a.pose;
    this.host.play(c, pose);
    if (a.kind === "chat") c.talk?.setVisible(true);
    this.clearTimer(c);
    c.life = this.time.delayedCall(a.stay, () => {
      c.life = null;
      this.finish(c);
    });
  }

  private finish(c: Character): void {
    const a = c.activity;
    c.activity = null;
    c.talk?.setVisible(false);
    if (a?.kind === "chat" && c.partner) {
      const other = this.find(c.partner);
      c.partner = null;
      if (other?.activity?.kind === "chat") {
        other.partner = null;
        this.finish(other);
      }
    }
    if (a?.carry) c.carrying = true;
    if (a?.spot === null) return this.plan(c); // stretched at the desk
    this.host.goHome(c);
  }

  /** A task (or leaving) interrupts whatever it was doing; a chat partner goes back too. */
  cancel(c: Character): void {
    this.clearTimer(c);
    const partner = c.partner ? this.find(c.partner) : null;
    c.activity = null;
    c.partner = null;
    c.carrying = false;
    c.talk?.setVisible(false);
    if (FREE.has(c.agent.status) === false) c.cheered = false;
    if (partner?.activity?.kind === "chat") {
      partner.partner = null;
      partner.activity = null;
      partner.talk?.setVisible(false);
      this.clearTimer(partner);
      this.host.goHome(partner);
    }
  }

  private startChat(c: Character, activity: Activity): void {
    const other = this.chatPartner(c);
    const spots = other ? chatSpots(c.cell, other.cell, this.taken(c, other)) : null;
    if (!other || !spots) return this.plan(c);
    this.clearTimer(other);
    c.partner = other.agent.id;
    other.partner = c.agent.id;
    c.activity = { ...activity, spot: spots[0] };
    other.activity = { ...activity, spot: spots[1] };
    for (const [who, spot] of [
      [c, spots[0]],
      [other, spots[1]],
    ] as const) {
      who.target = spot;
      this.host.walkTo(who, spot);
    }
  }

  /** Someone free at its desk, not busy with anything else. */
  private chatPartner(c: Character): Character | null {
    for (const other of this.host.characters()) {
      if (other === c || !this.isFree(other) || other.activity || other.carrying || other.path.length > 0) continue;
      return other;
    }
    return null;
  }

  private find(id: string): Character | null {
    for (const c of this.host.characters()) if (c.agent.id === id) return c;
    return null;
  }

  /** Places someone else stands on or heads for. */
  private taken(...me: Character[]): Set<string> {
    const out = new Set<string>();
    for (const c of this.host.characters()) {
      if (me.includes(c)) continue;
      out.add(`${c.cell.col},${c.cell.row}`);
      if (c.target) out.add(`${c.target.col},${c.target.row}`);
    }
    return out;
  }

  private clearTimer(c: Character): void {
    c.life?.remove(false);
    c.life = null;
  }
}
