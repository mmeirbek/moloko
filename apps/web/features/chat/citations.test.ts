import { describe, expect, it } from "vitest";

import { remarkCitations, splitCitations, type MdNode } from "./citations";

const known = new Set([1, 2, 3]);

describe("citations in an answer", () => {
  it("turn only exact [n] of a known source into links", () => {
    expect(splitCitations("Ты живёшь в Алматы [1]. И работаешь в банке [2][3].", known)).toEqual([
      "Ты живёшь в Алматы ",
      { cite: 1 },
      ". И работаешь в банке ",
      { cite: 2 },
      { cite: 3 },
      ".",
    ]);
    // Unknown numbers, other brackets and an index after a word stay as written.
    for (const text of ["See [7].", "[1, 2]", "[ 1]", "[1a]", "items[1]", "[01x]", "[[link]]"]) {
      expect(splitCitations(text, known)).toEqual([text]);
    }
    expect(splitCitations("[1]", new Set())).toEqual(["[1]"]);
    expect(splitCitations("", known)).toEqual([]);
  });

  it("leave code, links and other markup alone", () => {
    const tree: MdNode = {
      type: "root",
      children: [
        {
          type: "paragraph",
          children: [
            { type: "text", value: "Город [1] " },
            { type: "inlineCode", value: "arr [2]" },
            { type: "link", children: [{ type: "text", value: "ссылка [2]" }] },
            { type: "strong", children: [{ type: "text", value: "важно [3]" }] },
          ],
        },
        { type: "code", value: "print([1])" },
      ],
    };
    remarkCitations(known)()(tree);
    const paragraph = tree.children![0]!;
    expect(paragraph.children!.map((c) => c.type)).toEqual(["text", "citation", "text", "inlineCode", "link", "strong"]);
    expect(paragraph.children![1]!.data?.hProperties).toEqual({ dataCite: 1 });
    expect(paragraph.children![4]!.children![0]!.value).toBe("ссылка [2]");
    expect(paragraph.children![5]!.children!.map((c) => c.type)).toEqual(["text", "citation"]);
    expect(tree.children![1]).toEqual({ type: "code", value: "print([1])" });
  });
});
