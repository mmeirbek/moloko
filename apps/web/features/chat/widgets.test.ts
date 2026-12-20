import { describe, expect, it } from "vitest";

import type { MdNode } from "./citations";
import { fenceClosed, parseStats, remarkCallouts } from "./widgets";

const quote = (...texts: string[]): MdNode => ({
  type: "blockquote",
  children: [{ type: "paragraph", children: texts.map((value) => ({ type: "text", value })) }],
});

function run(node: MdNode): MdNode {
  const tree: MdNode = { type: "root", children: [node] };
  remarkCallouts()(tree);
  return tree.children![0]!;
}

describe("callouts", () => {
  it("turn a GitHub alert into a callout without its marker", () => {
    const node = run(quote("[!WARNING]\nНе забудь ", "бэкап"));
    expect(node.data?.hProperties).toEqual({ dataCallout: "warning" });
    expect(node.children![0]!.children!.map((c) => c.value)).toEqual(["Не забудь ", "бэкап"]);
    expect(run(quote("[!tip] Короче так")).data?.hProperties).toBeUndefined();
    expect(run(quote("[!Important]")).data?.hProperties).toEqual({ dataCallout: "warning" });
  });

  it("drop the marker's paragraph when nothing else is in it", () => {
    const node: MdNode = {
      type: "blockquote",
      children: [
        { type: "paragraph", children: [{ type: "text", value: "[!NOTE]" }] },
        { type: "paragraph", children: [{ type: "text", value: "Текст" }] },
      ],
    };
    expect(run(node).children!.map((c) => c.children![0]!.value)).toEqual(["Текст"]);
  });

  it("leave other quotes and unknown markers alone", () => {
    for (const texts of [["Просто цитата"], ["[!DANGER]\nx"], ["text [!NOTE]"], ["[NOTE]\nx"]]) {
      const node = run(quote(...texts));
      expect(node.data).toBeUndefined();
      expect(node.children![0]!.children!.map((c) => c.value)).toEqual(texts);
    }
  });
});

describe("stats", () => {
  it("parse value | label lines and clip long ones", () => {
    expect(parseStats("42 % | конверсия\n\n 1,2 млн ₸ |выручка за год \n")).toEqual([
      { value: "42 %", label: "конверсия" },
      { value: "1,2 млн ₸", label: "выручка за год" },
    ]);
    const long = parseStats(`${"9".repeat(40)} | ${"а".repeat(200)}`)![0]!;
    expect(long.value.length).toBe(24);
    expect(long.value.endsWith("…")).toBe(true);
    expect(long.label.length).toBe(80);
    expect(parseStats("a | b | c")).toEqual([{ value: "a", label: "b | c" }]);
  });

  it("refuse anything that is not one", () => {
    for (const code of ["", "  \n", "42 конверсия", "| пусто", "42 |", Array(9).fill("1 | x").join("\n")]) {
      expect(parseStats(code)).toBeNull();
    }
  });
});

describe("a fenced block", () => {
  const at = (source: string) => fenceClosed(source, 0, source.length);
  it("is closed only by its own fence", () => {
    expect(at("```mermaid\nflowchart LR\n  A --> B\n```")).toBe(true);
    expect(at("````mermaid\nA\n`````")).toBe(true);
    expect(at("~~~mermaid\nA\n~~~\n")).toBe(true);
    expect(at("```mermaid\nflowchart LR\n  A --> B")).toBe(false);
    expect(at("```mermaid\nflowchart LR\n  A -->")).toBe(false);
    expect(at("````mermaid\nA\n```")).toBe(false);
    expect(at("```mermaid")).toBe(false);
    expect(fenceClosed("x", undefined, 1)).toBe(false);
  });
});
