/*
 * moloko's phone app (apps/mobile, Capacitor) shows this web app in its own window and gives the
 * page one message channel, `molokoShell`: on iPhone a WebKit message handler, on Android a
 * WebMessageListener object that exists only for the server's own origin. Messages are JSON
 * strings; the app accepts them only from the main frame of the saved server address.
 * In a normal browser or the PWA there is no channel and nothing here does anything.
 */

export type ShellMessage = { type: "theme"; dark: boolean } | { type: "setup" };

type Channel = { postMessage(body: string): void };

type ShellWindow = {
  webkit?: { messageHandlers?: { molokoShell?: Channel } };
  molokoShell?: Channel;
};

function channel(w: unknown): Channel | null {
  if (!w || typeof w !== "object") return null;
  const win = w as ShellWindow;
  return win.webkit?.messageHandlers?.molokoShell ?? win.molokoShell ?? null;
}

/** True inside the phone app (not in a browser, not in the installed PWA). */
export function inMobileApp(w: unknown = typeof window === "undefined" ? undefined : window): boolean {
  return channel(w) !== null;
}

/** Sends one message to the phone app; false when there is no app around. */
export function postToShell(message: ShellMessage, w: unknown = typeof window === "undefined" ? undefined : window): boolean {
  const target = channel(w);
  if (!target) return false;
  try {
    target.postMessage(JSON.stringify(message));
    return true;
  } catch {
    return false;
  }
}
