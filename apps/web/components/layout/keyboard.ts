/**
 * The phone's on-screen keyboard. iPhone does not resize the page for it: it shrinks the visual
 * viewport and pans to the caret, so the bottom tab bar stays behind (or jumps over) the keyboard
 * and the send button below the caret can end up hidden. We only notice the keyboard here; the
 * hook marks <html data-keyboard> and the CSS reacts (`keyboard-open:` variant).
 */

/** Text you type into; a checkbox or a button does not open a keyboard. */
const NO_KEYBOARD = new Set(["button", "checkbox", "radio", "range", "color", "file", "submit", "reset", "image", "hidden"]);

export function opensKeyboard(el: { tagName: string; type?: string; isContentEditable?: boolean; readOnly?: boolean } | null): boolean {
  if (!el) return false;
  if (el.isContentEditable) return true;
  if (el.readOnly) return false;
  const tag = el.tagName.toLowerCase();
  if (tag === "textarea") return true;
  return tag === "input" && !NO_KEYBOARD.has((el.type ?? "text").toLowerCase());
}

/** Shorter than any phone keyboard, taller than Safari's toolbars showing and hiding. */
export const KEYBOARD_MIN_PX = 150;

/**
 * The keyboard is open when a typing field has focus and the visible area is much shorter than
 * the page's viewport. A pinch zoom also shrinks the visible area, so a zoomed page never counts.
 */
export function keyboardOpen(layoutHeight: number, visualHeight: number, scale: number, typing: boolean): boolean {
  return typing && scale < 1.01 && layoutHeight - visualHeight * scale > KEYBOARD_MIN_PX;
}
