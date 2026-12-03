import type { EventEnvelope, MessageOut } from "@moloko/shared-types";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DEFAULT_PREFS } from "@/lib/notifications/rules";

import { desktopNotice, inDesktopApp, lastExchange, notifyDesktop } from "./desktop";

const NOW = Date.parse("2026-12-03T12:00:00Z");

function event(type: string, payload: Record<string, unknown>): EventEnvelope {
  return { type, payload, timestamp: "2026-12-03T11:59:00Z" } as unknown as EventEnvelope;
}

const reachedOut = event("moloko.reached_out", { message_id: "m1", conversation_id: "c1", text: "Как прошёл день?" });
const approval = event("approval.required", { approval: { id: "a1", summary: "write a file", task_id: "t1" } });
const done = event("task.completed", { task: { id: "t1", title: "Отчёт", parent_task_id: null, result: "готово" } });

function message(role: string, id: string): MessageOut {
  return { id, role, content: id } as unknown as MessageOut;
}

describe("desktop notifications", () => {
  it("announce moloko writing first and approvals, once each", () => {
    const seen = new Set<string>();
    expect(desktopNotice(reachedOut, DEFAULT_PREFS, seen, NOW)?.kind).toBe("moloko");
    expect(desktopNotice(approval, DEFAULT_PREFS, seen, NOW)?.kind).toBe("approval");
    expect(desktopNotice(reachedOut, DEFAULT_PREFS, seen, NOW)).toBeNull();
    expect(desktopNotice(approval, DEFAULT_PREFS, seen, NOW)).toBeNull();
  });

  it("skip other kinds, kinds switched off on this device and old replayed events", () => {
    expect(desktopNotice(done, DEFAULT_PREFS, new Set(), NOW)).toBeNull();
    expect(desktopNotice(reachedOut, { ...DEFAULT_PREFS, moloko: false }, new Set(), NOW)).toBeNull();
    expect(desktopNotice(approval, DEFAULT_PREFS, new Set(), NOW + 60 * 60_000)).toBeNull();
  });
});

describe("desktop bridge", () => {
  afterEach(() => {
    delete (globalThis as { window?: unknown }).window;
  });

  it("is a no-op in a browser", () => {
    (globalThis as { window?: unknown }).window = {};
    expect(inDesktopApp()).toBe(false);
    expect(() => notifyDesktop("t", "b")).not.toThrow();
  });

  it("calls the app's notify command inside the desktop window", () => {
    const invoke = vi.fn(() => Promise.resolve());
    (globalThis as { window?: unknown }).window = { __TAURI__: { core: { invoke } } };
    expect(inDesktopApp()).toBe(true);
    notifyDesktop("moloko", "Как прошёл день?");
    expect(invoke).toHaveBeenCalledWith("notify", { title: "moloko", body: "Как прошёл день?" });
  });
});

describe("last exchange", () => {
  it("is the last question and the answer after it", () => {
    const q = message("user", "q2");
    const a = message("assistant", "a2");
    expect(lastExchange([message("user", "q1"), message("assistant", "a1"), q, a])).toEqual({ question: q, answer: a });
  });

  it("is a question alone while it waits or went to the agents", () => {
    const q = message("user", "q");
    expect(lastExchange([message("assistant", "a0"), q])).toEqual({ question: q });
  });

  it("is an answer alone when moloko wrote first", () => {
    const a = message("assistant", "hello");
    expect(lastExchange([a])).toEqual({ question: undefined, answer: a });
    expect(lastExchange([])).toEqual({});
  });
});
