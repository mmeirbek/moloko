import type { EventEnvelope } from "@moloko/shared-types";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RealtimeClient, type SnapshotSignal } from "./socket";
import { useRealtimeStore } from "./store";

class FakeSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static all: FakeSocket[] = [];
  readyState = FakeSocket.CONNECTING;
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public url: string) {
    FakeSocket.all.push(this);
  }
  send(data: string) {
    this.sent.push(JSON.parse(data));
  }
  /** A dead link: close() starts the handshake, but `close` never arrives. */
  close() {
    this.readyState = FakeSocket.CLOSING;
  }
  open() {
    this.readyState = FakeSocket.OPEN;
    this.onopen?.();
  }
  receive(frame: object) {
    this.onmessage?.({ data: JSON.stringify(frame) });
  }
}

const snapshot = { type: "snapshot", seq: 1, agents: [], tasks: [], runs: [], approvals: [] };

async function connected(client: RealtimeClient): Promise<FakeSocket> {
  client.start();
  await vi.advanceTimersByTimeAsync(0); // the CSRF token (from the cookie)
  const ws = FakeSocket.all.at(-1)!;
  ws.open();
  ws.receive(snapshot);
  return ws;
}

describe("RealtimeClient", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeSocket.all = [];
    vi.stubGlobal("WebSocket", FakeSocket);
    vi.stubGlobal("window", { location: { protocol: "http:", host: "moloko.test" } });
    vi.stubGlobal("document", { cookie: "moloko_csrf=t" });
    useRealtimeStore.getState().reset();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reconnects soon after waking when the open socket is dead", async () => {
    const client = new RealtimeClient({ onUnauthenticated: () => {} });
    const ws = await connected(client);
    expect(useRealtimeStore.getState().status).toBe("online");

    client.nudge(); // the phone woke up
    expect(ws.sent.at(-1)).toEqual({ type: "ping" });
    await vi.advanceTimersByTimeAsync(3_000);
    expect(useRealtimeStore.getState().status).not.toBe("online");
    await vi.advanceTimersByTimeAsync(1_000);
    expect(FakeSocket.all).toHaveLength(2);
    client.stop();
  });

  it("keeps a live socket after waking", async () => {
    const client = new RealtimeClient({ onUnauthenticated: () => {} });
    const ws = await connected(client);

    client.nudge();
    ws.receive({ type: "pong" });
    await vi.advanceTimersByTimeAsync(20_000);
    expect(FakeSocket.all).toHaveLength(1);
    expect(useRealtimeStore.getState().status).toBe("online");
    client.stop();
  });

  it("marks only a replacing snapshot as a resync", async () => {
    const client = new RealtimeClient({ onUnauthenticated: () => {} });
    const seen: boolean[] = [];
    client.subscribe((e: EventEnvelope) => {
      if (e.type === ("snapshot" as never)) seen.push((e as unknown as SnapshotSignal).resync);
    });
    const ws = await connected(client);
    ws.receive({ ...snapshot, seq: 50 });
    expect(seen).toEqual([false, true]);
    client.stop();
  });
});
