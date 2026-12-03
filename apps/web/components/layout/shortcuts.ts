/**
 * Desktop shortcuts, the same as in ChatGPT and Claude: ⌘/Ctrl+K — search, ⌘/Ctrl+Shift+O — a new
 * chat. They work from inside a text field too (that is where the hands are).
 */
export function shortcutTarget(e: { key: string; metaKey: boolean; ctrlKey: boolean; shiftKey: boolean; altKey: boolean }): string | null {
  if (!(e.metaKey || e.ctrlKey) || e.altKey) return null;
  const key = e.key.toLowerCase();
  if (key === "k" && !e.shiftKey) return "/search";
  if (key === "o" && e.shiftKey) return "/chat/new";
  return null;
}
