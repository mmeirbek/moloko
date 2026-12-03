import type { AgentOut } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { zoomFor } from "./office-canvas";
import { officeAgents } from "./office-view";

const agent = (id: string, agent_type: string, archived = false) =>
  ({
    id,
    agent_type,
    archived_at: archived ? "2026-01-01" : null,
  }) as unknown as AgentOut;

describe("the office", () => {
  it("shows the Orchestrator and the owner's agents — never old subagents or removed agents", () => {
    const all = [
      agent("o", "orchestrator"),
      agent("a", "autonomous"),
      agent("gone", "autonomous", true),
      agent("s", "subagent"),
    ];
    expect(officeAgents(all).map((a) => a.id)).toEqual(["o", "a"]);
  });

  it("scales the art by whole device pixels when that fills the width well", () => {
    // iPhone 14: 358 CSS px of map, 3 device px per CSS px, the tall office is 208 art px wide
    expect(zoomFor(358, null, 208, 368, 3)).toBe(5);
    // a desktop map 976 px wide at 1×: ×2 fills 85 %
    expect(zoomFor(976, null, 416, 224, 1)).toBe(2);
    // a narrow desktop panel: ×1 would fill only 62 %, so it scales smoothly instead
    expect(zoomFor(670, null, 416, 224, 1)).toBeCloseTo(670 / 416);
    // the island fits the height too
    expect(zoomFor(800, 200, 416, 224, 2)).toBeCloseTo(400 / 224);
  });
});
