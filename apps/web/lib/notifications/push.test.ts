import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", () => ({ api: { request: (...args: unknown[]) => request(...args) } }));

import { ApiError } from "@/lib/api/errors";

import { pushHealth, pushSupportState, syncPush } from "./push";
import { DEFAULT_PREFS } from "./rules";

const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 Version/18.5 Mobile/15E148 Safari/604.1";
const MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.5 Safari/605.1.15";

function device({ ua, standalone, push }: { ua: string; standalone: boolean; push: boolean }) {
  vi.stubGlobal("navigator", push ? { userAgent: ua, serviceWorker: {} } : { userAgent: ua });
  vi.stubGlobal("window", {
    matchMedia: () => ({ matches: standalone }),
    ...(push ? { PushManager: class {} } : {}),
  });
  vi.stubGlobal("Notification", push ? class {} : undefined);
}

describe("pushSupportState", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("an iPhone in a Safari tab is told to add moloko to the Home Screen (Safari hides push there)", () => {
    device({ ua: IPHONE, standalone: false, push: false });
    expect(pushSupportState()).toBe("homescreen");
  });

  it("an iPhone opened from the Home Screen can turn push on", () => {
    device({ ua: IPHONE, standalone: true, push: true });
    expect(pushSupportState()).toBe("yes");
  });

  it("a desktop browser with push can turn it on; one without says it is not supported", () => {
    device({ ua: MAC, standalone: false, push: true });
    expect(pushSupportState()).toBe("yes");
    device({ ua: MAC, standalone: false, push: false });
    expect(pushSupportState()).toBe("no");
  });

  it("inside the moloko phone app it says notifications come through the PWA, not the Home Screen steps", () => {
    device({ ua: `${IPHONE} MolokoApp/0.1`, standalone: false, push: false });
    expect(pushSupportState()).toBe("app");
  });
});

const NEW_KEY_BYTES = [4, 16, 65]; // "BBBB" in base64url
const OLD_KEY = new Uint8Array([1, 2, 3]).buffer;

function subscription(endpoint: string, key: ArrayBuffer) {
  return {
    endpoint,
    options: { applicationServerKey: key },
    unsubscribe: vi.fn(async () => true),
    toJSON: () => ({ endpoint, keys: { p256dh: "p".repeat(20), auth: "a".repeat(20) } }),
  };
}

function pushDevice(current: ReturnType<typeof subscription> | null, subscribe: (opts: { applicationServerKey: Uint8Array }) => unknown) {
  const pushManager = { getSubscription: vi.fn(async () => current), subscribe: vi.fn(async (o: { applicationServerKey: Uint8Array }) => subscribe(o)) };
  vi.stubGlobal("navigator", { userAgent: MAC, serviceWorker: { ready: Promise.resolve({ pushManager }) } });
  vi.stubGlobal("window", { matchMedia: () => ({ matches: false }), PushManager: class {} });
  vi.stubGlobal("Notification", { permission: "granted" });
  return pushManager;
}

describe("syncPush", () => {
  const prefs = { ...DEFAULT_PREFS, push: true };
  beforeEach(() => {
    request.mockReset();
    request.mockImplementation(async (path: string) => (path === "/push/key" ? { public_key: "BBBB" } : {}));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("replaces a subscription made for an old server key (pushes to it could never arrive)", async () => {
    const old = subscription("https://push.example/old", OLD_KEY);
    const pm = pushDevice(old, () => subscription("https://push.example/new", new Uint8Array(NEW_KEY_BYTES).buffer));
    await syncPush(prefs, "en");
    expect(old.unsubscribe).toHaveBeenCalled();
    expect([...pm.subscribe.mock.calls[0]![0].applicationServerKey]).toEqual(NEW_KEY_BYTES);
    const registered = request.mock.calls.find(([path]) => path === "/push/subscriptions")![1].body;
    expect(registered.endpoint).toBe("https://push.example/new");
    expect(pushHealth()).toBe("ok");
  });

  it("keeps a subscription made for the current key", async () => {
    const current = subscription("https://push.example/same", new Uint8Array(NEW_KEY_BYTES).buffer);
    const pm = pushDevice(current, () => null);
    await syncPush(prefs, "en");
    expect(pm.subscribe).not.toHaveBeenCalled();
    expect(current.unsubscribe).not.toHaveBeenCalled();
  });

  it("reports push as broken when the browser will not subscribe without a tap (iPhone)", async () => {
    pushDevice(null, () => {
      throw new DOMException("needs a user gesture", "NotAllowedError");
    });
    await expect(syncPush(prefs, "en")).rejects.toThrow();
    expect(pushHealth()).toBe("broken");
  });

  it("does not call push broken while the server cannot be reached", async () => {
    pushDevice(subscription("https://push.example/same", new Uint8Array(NEW_KEY_BYTES).buffer), () => null);
    request.mockRejectedValue(ApiError.network(new Error("offline")));
    await expect(syncPush(prefs, "en")).rejects.toThrow();
    expect(pushHealth()).toBe("unknown");
  });
});
