import { describe, expect, it } from "vitest";

import { sharedDraft } from "./shared-draft";

describe("sharedDraft", () => {
  it("is null without a share", () => {
    expect(sharedDraft("")).toBeNull();
    expect(sharedDraft("?model=1")).toBeNull();
    expect(sharedDraft("?text=%20%20")).toBeNull();
  });

  it("joins title, text and link", () => {
    expect(sharedDraft("?title=Статья&text=Почитай&url=https%3A%2F%2Fx.org%2Fa")).toBe("Статья\nПочитай\nhttps://x.org/a");
    expect(sharedDraft(new URLSearchParams({ text: "a & b" }))).toBe("a & b");
  });

  it("does not repeat what the text already has", () => {
    expect(sharedDraft("?text=see+https%3A%2F%2Fx.org&url=https%3A%2F%2Fx.org")).toBe("see https://x.org");
    expect(sharedDraft("?title=Hi&text=Hi+there")).toBe("Hi there");
  });

  it("cuts very long shares", () => {
    expect(sharedDraft(`?text=${"a".repeat(9000)}`)).toHaveLength(8000);
  });
});
