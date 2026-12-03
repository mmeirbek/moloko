/**
 * The agent panel: a bottom sheet on phones (Cubicle's pattern), a side panel on wider screens.
 * The drag logic is pure so it is tested without a browser.
 */
export const PHONE_MAX_WIDTH = 767;
/** Dragged down this far (or a quick flick) closes the sheet. */
export const CLOSE_DISTANCE = 96;
export const FLICK_SPEED = 0.6; // px per ms

export function isPhone(width: number): boolean {
  return width <= PHONE_MAX_WIDTH;
}

/** How far the sheet follows the finger: freely down, barely up (it is already open). */
export function dragOffset(dy: number): number {
  return dy >= 0 ? dy : Math.max(-24, dy / 4);
}

/** Close on release? `speed` is the downward speed at release (px/ms). */
export function shouldClose(dy: number, speed: number, height: number): boolean {
  if (dy <= 0) return false;
  return dy > Math.min(CLOSE_DISTANCE, height * 0.35) || (speed > FLICK_SPEED && dy > 12);
}
