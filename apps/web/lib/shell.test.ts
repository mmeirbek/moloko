import { describe, expect, it, vi } from "vitest";

import { inMobileApp, postToShell } from "./shell";

describe("phone app channel", () => {
  it("is absent in a browser", () => {
    expect(inMobileApp({})).toBe(false);
    expect(inMobileApp(undefined)).toBe(false);
    expect(inMobileApp({ webkit: { messageHandlers: {} } })).toBe(false);
    expect(postToShell({ type: "setup" }, {})).toBe(false);
  });

  it("posts JSON through the iPhone message handler", () => {
    const postMessage = vi.fn();
    const w = { webkit: { messageHandlers: { molokoShell: { postMessage } } } };
    expect(inMobileApp(w)).toBe(true);
    expect(postToShell({ type: "theme", dark: true }, w)).toBe(true);
    expect(postMessage).toHaveBeenCalledWith('{"type":"theme","dark":true}');
  });

  it("posts JSON through the Android listener object", () => {
    const postMessage = vi.fn();
    const w = { molokoShell: { postMessage } };
    expect(inMobileApp(w)).toBe(true);
    expect(postToShell({ type: "setup" }, w)).toBe(true);
    expect(postMessage).toHaveBeenCalledWith('{"type":"setup"}');
  });

  it("swallows a failing channel", () => {
    const w = { molokoShell: { postMessage: () => { throw new Error("gone"); } } };
    expect(postToShell({ type: "setup" }, w)).toBe(false);
  });
});
