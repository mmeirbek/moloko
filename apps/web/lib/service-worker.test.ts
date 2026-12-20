import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it, vi } from "vitest";

const SOURCE = readFileSync(fileURLToPath(new URL("../public/sw.js", import.meta.url)), "utf8");

type Handler = (event: Record<string, unknown>) => void;

/** Runs public/sw.js against a fake worker scope and returns its event handlers. */
function loadWorker(scope: { clients?: unknown; caches?: unknown; fetch?: unknown }) {
  const handlers: Record<string, Handler> = {};
  const self = {
    addEventListener: (type: string, fn: Handler) => (handlers[type] = fn),
    location: { origin: "https://moloko.test" },
    clients: scope.clients,
    registration: {},
  };
  new Function("self", "caches", "fetch", SOURCE)(self, scope.caches, scope.fetch);
  return handlers;
}

function fire(handler: Handler, extra: Record<string, unknown>): Promise<unknown> {
  let done: Promise<unknown> = Promise.resolve();
  handler({ waitUntil: (p: Promise<unknown>) => (done = p), ...extra });
  return done;
}

describe("service worker", () => {
  it("opens a new window when the open one cannot be steered to the notification's page", async () => {
    const win = { navigate: vi.fn(() => Promise.reject(new TypeError("not controlled"))), focus: vi.fn() };
    const clients = { matchAll: vi.fn(async () => [win]), openWindow: vi.fn(async () => null) };
    const { notificationclick } = loadWorker({ clients });
    await fire(notificationclick!, { notification: { close: () => {}, data: { url: "/approvals" } } });
    expect(clients.openWindow).toHaveBeenCalledWith("/approvals");
  });

  it("keeps only the newest build files and never touches the offline page's cache", async () => {
    const stores: Record<string, string[]> = { "moloko-v6": ["/offline.html"], "moloko-static": [] };
    const cacheFor = (name: string) => ({
      put: async (req: { url: string }) => void stores[name]!.push(req.url),
      keys: async () => stores[name]!.map((url) => ({ url })),
      delete: async (req: { url: string }) => void (stores[name] = stores[name]!.filter((u) => u !== req.url)),
    });
    const caches = { match: async () => undefined, open: async (name: string) => cacheFor(name) };
    const response = { ok: true, clone: () => response };
    const { fetch: onFetch } = loadWorker({ caches, fetch: async () => response });
    for (let i = 0; i < 305; i++) {
      const url = `https://moloko.test/_next/static/chunks/${i}.js`;
      let answered: Promise<unknown> = Promise.resolve();
      const kept: Promise<unknown>[] = [];
      onFetch!({
        request: { method: "GET", url },
        respondWith: (p: Promise<unknown>) => (answered = p),
        waitUntil: (p: Promise<unknown>) => kept.push(p),
      });
      await answered;
      await Promise.all(kept);
    }
    expect(stores["moloko-static"]).toHaveLength(300);
    expect(stores["moloko-static"]![0]).toBe("https://moloko.test/_next/static/chunks/5.js");
    expect(stores["moloko-v6"]).toEqual(["/offline.html"]);
  });
});
