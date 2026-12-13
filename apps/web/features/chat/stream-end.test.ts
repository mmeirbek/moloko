import { describe, expect, it } from "vitest";

import { streamEnd } from "./stream-end";

const offline = new TypeError("Load failed");

describe("streamEnd", () => {
  it("is a drop, not an error, when the connection breaks mid-answer", () => {
    expect(streamEnd(offline, true, true)).toBe("dropped");
  });

  it("is a drop when the stream ends quietly before the final message", () => {
    expect(streamEnd(null, true, true)).toBe("dropped");
  });

  it("is an error only when the server never took the message", () => {
    expect(streamEnd(offline, false, false)).toBe("rejected");
  });

  it("is done once the final message arrived or the message waits in line", () => {
    expect(streamEnd(null, true, false)).toBe("done");
    expect(streamEnd(offline, true, false)).toBe("done");
  });

  it("ignores leaving the page", () => {
    expect(streamEnd(new DOMException("aborted", "AbortError"), true, true)).toBe("aborted");
  });
});
