/* moloko service worker (spec Sprint 8: PWA).
 * - App shell only: hashed static files are cached; pages are network-first with an
 *   offline fallback. API and WebSocket traffic is NEVER cached — the backend is the
 *   single source of truth, a stale copy of state must not be shown as current.
 * - Opens the right page when a notification is clicked.
 */
const VERSION = "moloko-v5"; // v5: build files moved to STATIC (drops v4's unbounded copy)
// Hashed build files, cached as they are requested. Every build adds new names, so only the
// newest STATIC_LIMIT are kept (an evicted one is simply fetched again). Separate from
// VERSION so pruning can never touch the offline page.
const STATIC = "moloko-static";
const STATIC_LIMIT = 300;
const OFFLINE_URL = "/offline.html";
const PRECACHE = [OFFLINE_URL, "/icons/icon-192.png", "/icons/icon-512.png", "/icons/badge-96.png", "/icons/cow-sleep.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(VERSION)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION && k !== STATIC).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/ws/")) return; // never cached

  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/")) {
    event.respondWith(
      caches.match(request).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            if (response.ok) {
              const copy = response.clone();
              event.waitUntil(caches.open(STATIC).then((cache) => cache.put(request, copy).then(() => prune(cache))));
            }
            return response;
          }),
      ),
    );
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
  }
});

/** Drop the oldest entries past STATIC_LIMIT (cache keys come back in insertion order). */
async function prune(cache) {
  const keys = await cache.keys();
  await Promise.all(keys.slice(0, Math.max(0, keys.length - STATIC_LIMIT)).map((key) => cache.delete(key)));
}

// Web Push: show the notification unless the owner is looking at moloko right now.
self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { title: "moloko", body: event.data ? event.data.text() : "" };
  }
  event.waitUntil(
    Promise.all([
      self.clients.matchAll({ type: "window", includeUncontrolled: true }),
      self.registration.pushManager.getSubscription().catch(() => null),
    ]).then(([windows, subscription]) => {
      // Apple (iPhone, iPad, Safari) revokes the subscription when a push shows nothing,
      // so there it is always shown; elsewhere an open, focused moloko shows its own toast.
      const apple = Boolean(subscription && /push\.apple\.com/.test(subscription.endpoint));
      if (!apple && windows.some((w) => w.focused && w.visibilityState === "visible")) return undefined;
      return self.registration.showNotification(data.title || "moloko", {
        body: data.body || "",
        tag: data.tag,
        icon: "/icons/icon-192.png",
        badge: "/icons/badge-96.png",
        data: { url: data.url || "/" },
      });
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(openTarget(target));
});

/** Show `target` in an open moloko window, or open a new one if none can be steered there. */
async function openTarget(target) {
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  for (const win of windows) {
    try {
      // navigate() rejects for a window this worker does not control yet.
      const shown = await win.navigate(target);
      if (shown) return shown.focus();
    } catch {
      // try the next window
    }
  }
  return self.clients.openWindow(target);
}

// The browser replaced the push subscription (expired or rotated). Re-subscribe with the same
// key if it did not, and tell the server. The page re-registers on its next start anyway
// (lib/notifications/push.ts syncPush), with the owner's chosen kinds.
self.addEventListener("pushsubscriptionchange", (event) => {
  event.waitUntil(
    (async () => {
      const key = event.oldSubscription && event.oldSubscription.options.applicationServerKey;
      const sub =
        event.newSubscription ||
        (key ? await self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }) : null);
      if (!sub) return;
      // A worker cannot read the CSRF cookie: ask for the token like the app's socket does.
      const csrf = await fetch("/api/v1/auth/csrf").then((r) => (r.ok ? r.json() : null));
      if (!csrf) return;
      const json = sub.toJSON();
      await fetch("/api/v1/push/subscriptions", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf.csrf_token },
        // The server carries the owner's choices over from the subscription this one renews.
        body: JSON.stringify({
          endpoint: json.endpoint,
          keys: json.keys,
          replaces: event.oldSubscription ? event.oldSubscription.endpoint : undefined,
        }),
      });
    })().catch(() => undefined),
  );
});
