import { describe, expect, it } from "vitest";

import { patchLines } from "./task-checkpoints";

describe("patchLines", () => {
  it("drops git's header and keeps a removed line that starts with dashes", () => {
    const patch = ["diff --git a/q.sql b/q.sql", "index 1..2 100644", "--- a/q.sql", "+++ b/q.sql", "@@ -1,2 +1,2 @@", " select 1;", "--- old comment", "+-- new comment", ""].join("\n");
    expect(patchLines(patch)).toEqual([
      { kind: "hunk", text: "@@ -1,2 +1,2 @@" },
      { kind: "same", text: " select 1;" },
      { kind: "del", text: "--- old comment" },
      { kind: "add", text: "+-- new comment" },
    ]);
  });
});
