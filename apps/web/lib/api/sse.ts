export interface SseEvent {
  event: string;
  data: unknown;
}

/** Nothing arrived for `idleMs`: the connection died without closing (e.g. a phone that slept). */
export class SseIdleError extends Error {
  constructor() {
    super("event stream went silent");
    this.name = "SseIdleError";
  }
}

/**
 * Fails (`dead` rejects) after `idleMs` without data. Timers may stand still while a phone
 * sleeps, so on waking the wall clock decides too: no data for half of `idleMs` (several
 * heartbeats) means the link died while the phone slept.
 */
function watchdog(idleMs: number) {
  let last = Date.now();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let fail!: () => void;
  const dead = new Promise<never>((_, reject) => {
    fail = () => reject(new SseIdleError());
  });
  dead.catch(() => undefined); // not every rejection has a reader waiting
  const arm = () => {
    clearTimeout(timer);
    timer = setTimeout(fail, idleMs);
  };
  const onWake = () => {
    if (document.visibilityState === "visible" && Date.now() - last > idleMs / 2) fail();
  };
  const watchWake = typeof document !== "undefined";
  if (watchWake) document.addEventListener("visibilitychange", onWake);
  arm();
  return {
    dead,
    alive() {
      last = Date.now();
      arm();
    },
    stop() {
      clearTimeout(timer);
      if (watchWake) document.removeEventListener("visibilitychange", onWake);
    },
  };
}

/**
 * Parse a text/event-stream body into events. Comments (heartbeats) are skipped. With `idleMs`
 * (only for servers that send heartbeats) a stream that went silent, like one a sleeping phone
 * lost, throws SseIdleError instead of hanging forever.
 */
export async function* readSse(body: ReadableStream<Uint8Array>, opts: { idleMs?: number } = {}): AsyncGenerator<SseEvent> {
  const decoder = new TextDecoderStream() as unknown as ReadableWritablePair<string, Uint8Array>;
  const reader = body.pipeThrough(decoder).getReader();
  const watch = opts.idleMs === undefined ? null : watchdog(opts.idleMs);
  let buffer = "";
  try {
    while (true) {
      let chunk: ReadableStreamReadResult<string>;
      try {
        chunk = await (watch ? Promise.race([reader.read(), watch.dead]) : reader.read());
      } catch (error) {
        if (error instanceof SseIdleError) void reader.cancel().catch(() => undefined);
        throw error;
      }
      const { value, done } = chunk;
      if (done) break;
      watch?.alive();
      buffer += value;
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const parsed = parseFrame(frame);
        if (parsed) yield parsed;
        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    watch?.stop();
    reader.releaseLock();
  }
}

export function parseFrame(frame: string): SseEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of frame.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (data.length === 0) return null;
  try {
    return { event, data: JSON.parse(data.join("\n")) };
  } catch {
    return null;
  }
}
