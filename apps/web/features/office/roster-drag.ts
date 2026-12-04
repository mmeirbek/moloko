/**
 * Dragging an agent from the roster onto the office map, without a library: pointer events work
 * for the mouse and for touch. On a phone the roster row scrolls sideways, so a finger has to
 * hold still for a moment (long press) before it picks the agent up; moving earlier is a scroll.
 * Pure: the component feeds it pointer positions and times, tests do the same.
 */

/** How long a finger holds an agent before it is picked up. */
export const LONG_PRESS_MS = 350;
/** How far a pointer may move and still count as a tap (px). */
export const SLOP_PX = 8;

export interface Press {
  pointerType: string;
  x: number;
  y: number;
  at: number;
  dragging: boolean;
}

export function press(pointerType: string, x: number, y: number, at: number): Press {
  return { pointerType, x, y, at, dragging: false };
}

/** Is the press, still in place, held long enough to pick the agent up (touch only)? */
export function heldLongEnough(p: Press, now: number): boolean {
  return p.pointerType === "touch" && now - p.at >= LONG_PRESS_MS;
}

/** A pointer moved: picks the agent up, waits, or (touch, too early) gives way to scrolling. */
export function moved(p: Press, x: number, y: number, now: number): "drag" | "wait" | "scroll" {
  if (p.dragging) return "drag";
  const far = Math.hypot(x - p.x, y - p.y) > SLOP_PX;
  if (p.pointerType === "touch") {
    if (heldLongEnough(p, now)) return "drag";
    return far ? "scroll" : "wait";
  }
  return far ? "drag" : "wait";
}

/** The pointer was released: a tap opens the agent, a drag over the map drops it there. */
export function released(p: Press, overMap: boolean): "tap" | "drop" | "cancel" {
  if (!p.dragging) return "tap";
  return overMap ? "drop" : "cancel";
}

/** The prompt shown where an agent was dropped: a task for it, or none. */
export interface DropPrompt {
  agentId: string;
  name: string;
}

export type RunAgent = (agentId: string, body: { title: string; description: string }) => Promise<unknown>;

/**
 * «Поручить»: a task for the dropped agent through the task API (it then walks to a free desk
 * by itself); an empty title, like «Без задачи», leaves it strolling in the office.
 */
export async function assignDropped(prompt: DropPrompt, title: string, run: RunAgent): Promise<"task" | "idle"> {
  const text = title.trim();
  if (!text) return "idle";
  await run(prompt.agentId, { title: text, description: "" });
  return "task";
}
