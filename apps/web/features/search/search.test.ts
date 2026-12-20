import { describe, expect, it } from "vitest";

import { hitHref } from "./search-view";

const base = { source_id: "s", title: "t", snippet: "", score: 1, mode: "semantic", agent_id: null, workspace_id: null, conversation_id: null };

describe("search hits", () => {
  it("link to where the thing lives", () => {
    expect(hitHref({ ...base, source_type: "attachment", conversation_id: "c1" })).toBe("/chat/c1");
    expect(hitHref({ ...base, source_type: "memory", agent_id: "a1" })).toBe("/settings/memory");
    expect(hitHref({ ...base, source_type: "file", workspace_id: "w" })).toBe("/settings/integrations");
    expect(hitHref({ ...base, source_type: "episode" })).toBe("/settings/memory#episodes");
  });

  it("link work history to the task and the chat", () => {
    expect(hitHref({ ...base, source_type: "task", source_id: "t1", agent_id: "a1" })).toBe("/tasks/t1");
    expect(hitHref({ ...base, source_type: "chat_message", conversation_id: "c2" })).toBe("/chat/c2");
  });
});
