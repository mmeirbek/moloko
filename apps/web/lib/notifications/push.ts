import { api } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

import type { NotificationKind, NotificationPrefs } from "./rules";

/** Web Push for this device (notifications while moloko is closed). */
export function pushSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    typeof Notification !== "undefined"
  );
}

/**
 * What this device can do: "yes" — Web Push works here; "app" — inside the moloko phone app
 * (apps/mobile), whose web view gets no push at all: notifications come through the Home
 * Screen PWA (iPhone) or Chrome (Android); "homescreen" — an iPhone/iPad in a Safari tab:
 * Safari hides push (and even `PushManager`) until moloko is added to the Home Screen and
 * opened from there; "no" — not supported.
 */
export function pushSupportState(): "yes" | "app" | "homescreen" | "no" {
  if (inMolokoApp()) return "app";
  if (needsHomeScreen()) return "homescreen";
  return pushSupported() ? "yes" : "no";
}

/** The Capacitor wrapper appends this to its user agent (apps/mobile/capacitor.config.json). */
export function inMolokoApp(): boolean {
  return typeof navigator !== "undefined" && /\bMolokoApp\//.test(navigator.userAgent);
}

/**
 * Whether push still reaches this device: "broken" when it is switched on here but the last
 * check could not keep the server's subscription current (permission revoked, the browser
 * dropped the subscription and would not make a new one without a tap, the server refused).
 */
export type PushHealth = "unknown" | "ok" | "broken";
let health: PushHealth = "unknown";
const healthListeners = new Set<() => void>();
function setHealth(next: PushHealth) {
  health = next;
  for (const listener of healthListeners) listener();
}
export const pushHealth = () => health;
export function subscribePushHealth(listener: () => void): () => void {
  healthListeners.add(listener);
  return () => healthListeners.delete(listener);
}

export function needsHomeScreen(): boolean {
  if (typeof window === "undefined") return false;
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent);
  const standalone =
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return ios && !standalone;
}

export function urlBase64ToUint8Array(base64: string): Uint8Array<ArrayBuffer> {
  const padded = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(padded);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export function kindsOf(prefs: NotificationPrefs): NotificationKind[] {
  return (["approval", "taskDone", "taskFailed", "budget", "moloko"] as const).filter((k) => prefs[k]);
}

function deviceLabel(): string {
  const ua = navigator.userAgent;
  if (/iPhone|iPad/.test(ua)) return "iPhone/iPad";
  if (/Android/.test(ua)) return "Android";
  if (/Mac OS X/.test(ua)) return "Mac";
  if (/Windows/.test(ua)) return "Windows";
  return "Browser";
}

async function register(sub: PushSubscription, prefs: NotificationPrefs, locale: string) {
  const json = sub.toJSON() as { endpoint: string; keys: { p256dh: string; auth: string } };
  await api.request("/push/subscriptions", {
    method: "POST",
    body: { endpoint: json.endpoint, keys: json.keys, kinds: kindsOf(prefs), locale, label: deviceLabel() },
  });
}

function sameKey(sub: PushSubscription, key: Uint8Array): boolean {
  const current = sub.options?.applicationServerKey;
  if (!current) return true; // the browser does not say: keep it
  const bytes = new Uint8Array(current);
  return bytes.length === key.length && bytes.every((b, i) => b === key[i]);
}

/** Subscribe (or keep the current subscription if it was made for the server's key) and tell the server. */
async function subscribeAndRegister(prefs: NotificationPrefs, locale: string): Promise<void> {
  const reg = await navigator.serviceWorker.ready;
  const { public_key } = await api.request<{ public_key: string }>("/push/key");
  const key = urlBase64ToUint8Array(public_key);
  let sub = await reg.pushManager.getSubscription();
  if (sub && !sameKey(sub, key)) {
    // Made for another key (the server's keys were replaced): pushes to it can never arrive.
    await sub.unsubscribe();
    sub = null;
  }
  sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  await register(sub, prefs, locale);
  setHealth("ok");
}

/** Turn push on (from a tap: iOS lets a page subscribe only inside a user gesture). */
export async function enablePush(prefs: NotificationPrefs, locale: string): Promise<void> {
  if ((await Notification.requestPermission()) !== "granted") throw new Error("permission");
  await subscribeAndRegister(prefs, locale);
}

export async function disablePush(): Promise<void> {
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  if (!sub) return;
  await api
    .request(`/push/subscriptions?${new URLSearchParams({ endpoint: sub.endpoint })}`, { method: "DELETE" })
    .catch(() => undefined);
  await sub.unsubscribe();
  setHealth("unknown");
}

/** On app start and when preferences change: the server knows this device's current
 *  subscription (browsers may rotate it) and which kinds it wants. */
export async function syncPush(prefs: NotificationPrefs, locale: string): Promise<void> {
  if (pushSupportState() !== "yes" || !prefs.push) return setHealth("unknown");
  try {
    if (Notification.permission !== "granted") throw new Error("permission");
    await subscribeAndRegister(prefs, locale);
  } catch (error) {
    // Offline is not broken: the next start tries again. Anything else is shown in
    // Settings → Notifications with a button to fix it.
    setHealth(error instanceof ApiError && error.code === "network_error" ? "unknown" : "broken");
    throw error;
  }
}
