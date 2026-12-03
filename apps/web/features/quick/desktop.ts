import type { EventEnvelope, MessageOut } from "@moloko/shared-types";

import { noticeFor, type Notice, type NotificationKind, type NotificationPrefs } from "@/lib/notifications/rules";

/**
 * The contract with the desktop app (apps/desktop) when /quick runs in its window: one command,
 * `notify({title, body})`, which shows a desktop notification. The app grants the server's pages
 * nothing else.
 */
type TauriCore = { invoke: (command: string, args?: Record<string, unknown>) => Promise<unknown> };

function tauriCore(): TauriCore | undefined {
  if (typeof window === "undefined") return undefined;
  return (window as unknown as { __TAURI__?: { core?: TauriCore } }).__TAURI__?.core;
}

/** True inside the desktop app's window. */
export function inDesktopApp(): boolean {
  return tauriCore() !== undefined;
}

/** Shows a desktop notification; a no-op in a browser. */
export function notifyDesktop(title: string, body: string): void {
  void tauriCore()
    ?.invoke("notify", { title, body })
    .catch(() => undefined);
}

/** What the desktop window announces: moloko writing first and anything that waits for approval. */
const DESKTOP_KINDS: ReadonlySet<NotificationKind> = new Set(["moloko", "approval"]);

/** The event's notice if the desktop should show it now (kind, this device's settings, once per key). */
export function desktopNotice(
  event: EventEnvelope,
  prefs: NotificationPrefs,
  seen: Set<string>,
  now: number = Date.now(),
): Notice | null {
  const notice = noticeFor(event, now);
  if (!notice || !DESKTOP_KINDS.has(notice.kind) || !prefs[notice.kind] || seen.has(notice.key)) return null;
  seen.add(notice.key);
  return notice;
}

/** The last exchange of a chat: the owner's last question and the answer after it (if any).
 *  A chat moloko started itself has an answer without a question. */
export function lastExchange(messages: readonly MessageOut[]): { question?: MessageOut; answer?: MessageOut } {
  const last = messages.at(-1);
  if (!last) return {};
  if (last.role === "user") return { question: last };
  const before = messages.at(-2);
  return { question: before?.role === "user" ? before : undefined, answer: last };
}
