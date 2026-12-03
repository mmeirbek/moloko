import type { MessageOut } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { opLabel, withOp } from "./memory-ops";

const answer = { id: "a1", role: "assistant", content: "", status: "streaming", memory_used: null } as unknown as MessageOut;

describe("memory ops in the thread", () => {
  it("adds live ops to the answer once", () => {
    const remembered = { op: "remember", title: "Город", id: "op1", undo: "m1" };
    const once = withOp(answer, remembered);
    expect(once.memory_used?.ops).toEqual([{ op: "remember", title: "Город", id: "op1", undo: "m1", undone: false }]);
    // The same op again (a re-attached stream): still once. Searches have no id: each counts.
    expect(withOp(once, remembered).memory_used?.ops).toHaveLength(1);
    const searched = withOp(withOp(once, { op: "search", title: "кофе" }), { op: "search", title: "чай" });
    expect(searched.memory_used?.ops?.map((o) => o.title)).toEqual(["Город", "кофе", "чай"]);
  });

  it("says a search is running only while the answer is", () => {
    expect(opLabel({ op: "search", title: "x" }, true)).toBe("searching");
    expect(opLabel({ op: "search", title: "x" }, false)).toBe("searched");
    expect(opLabel({ op: "forget", title: "x" }, false)).toBe("forgot");
  });
});
