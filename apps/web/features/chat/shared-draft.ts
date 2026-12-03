/** The most text a share may put in the composer. */
const LIMIT = 8000;

/**
 * Text shared into moloko — from the phone app (`/chat/new?title=…&text=…`) or the PWA's Web
 * Share Target (`title`, `text`, `url`) — as one composer draft: title, text and link on their
 * own lines, without repeating a link the text already has. Null when nothing was shared.
 */
export function sharedDraft(search: string | URLSearchParams): string | null {
  const params = typeof search === "string" ? new URLSearchParams(search) : search;
  const title = params.get("title")?.trim() ?? "";
  const text = params.get("text")?.trim() ?? "";
  const url = params.get("url")?.trim() ?? "";
  const parts: string[] = [];
  if (title && !text.startsWith(title)) parts.push(title);
  if (text) parts.push(text);
  if (url && !text.includes(url)) parts.push(url);
  const draft = parts.join("\n").slice(0, LIMIT);
  return draft ? draft : null;
}
