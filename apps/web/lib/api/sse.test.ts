import { afterEach, describe, expect, it, vi } from "vitest";

import { parseFrame, readSse, SseIdleError } from "./sse";

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const c of chunks) controller.enqueue(enc.encode(c));
      controller.close();
    },
  });
}

describe("sse", () => {
  it("parses events split across chunks and skips heartbeats", async () => {
    const body = streamOf([
      'event: message.delta\ndata: {"text":"Hel',
      'lo"}\n\n: ping\n\nevent: message.completed\n',
      'data: {"message":{"id":"1"}}\n\n',
    ]);
    const events = [];
    for await (const e of readSse(body)) events.push(e);
    expect(events).toEqual([
      { event: "message.delta", data: { text: "Hello" } },
      { event: "message.completed", data: { message: { id: "1" } } },
    ]);
  });

  it("ignores malformed frames", () => {
    expect(parseFrame("event: x\ndata: {not json")).toBeNull();
    expect(parseFrame(": comment only")).toBeNull();
  });

  describe("idle timeout", () => {
    afterEach(() => {
      vi.useRealTimers();
      vi.unstubAllGlobals();
    });

    /** A stream we feed by hand, like a connection that may go quiet. */
    function liveStream() {
      const enc = new TextEncoder();
      let feed!: ReadableStreamDefaultController<Uint8Array>;
      let cancelled = false;
      const body = new ReadableStream<Uint8Array>({
        start: (c) => void (feed = c),
        cancel: () => void (cancelled = true),
      });
      return {
        body,
        send: (text: string) => feed.enqueue(enc.encode(text)),
        close: () => feed.close(),
        cancelled: () => cancelled,
      };
    }

    it("a silent stream (a phone woke with a dead connection) fails instead of hanging", async () => {
      vi.useFakeTimers();
      const s = liveStream();
      const events: unknown[] = [];
      const done = (async () => {
        for await (const e of readSse(s.body, { idleMs: 40_000 })) events.push(e);
      })();
      const failed = expect(done).rejects.toBeInstanceOf(SseIdleError);
      s.send('event: message.delta\ndata: {"text":"Hi"}\n\n');
      await vi.advanceTimersByTimeAsync(40_000);
      await failed;
      expect(events).toEqual([{ event: "message.delta", data: { text: "Hi" } }]);
      expect(s.cancelled()).toBe(true);
    });

    it("a phone that wakes after its timers stood still notices the dead stream at once", async () => {
      vi.useFakeTimers();
      const page = Object.assign(new EventTarget(), { visibilityState: "hidden" });
      vi.stubGlobal("document", page);
      const s = liveStream();
      const done = (async () => {
        for await (const _ of readSse(s.body, { idleMs: 40_000 })) void _;
      })();
      const failed = expect(done).rejects.toBeInstanceOf(SseIdleError);
      await vi.advanceTimersByTimeAsync(0);
      // Asleep for ten minutes: the wall clock moved, the timers did not.
      vi.setSystemTime(Date.now() + 10 * 60_000);
      page.visibilityState = "visible";
      page.dispatchEvent(new Event("visibilitychange"));
      await failed;
    });

    it("heartbeats keep a quiet stream open", async () => {
      vi.useFakeTimers();
      const s = liveStream();
      const events: unknown[] = [];
      const done = (async () => {
        for await (const e of readSse(s.body, { idleMs: 40_000 })) events.push(e);
      })();
      for (let i = 0; i < 4; i++) {
        await vi.advanceTimersByTimeAsync(15_000);
        s.send(": ping\n\n");
      }
      s.send('event: message.completed\ndata: {"message":{"id":"1"}}\n\n');
      await vi.advanceTimersByTimeAsync(0);
      expect(events).toEqual([{ event: "message.completed", data: { message: { id: "1" } } }]);
      expect(s.cancelled()).toBe(false);
      s.close();
      await done;
    });
  });
});
