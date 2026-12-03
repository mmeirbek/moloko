import { describe, expect, it } from "vitest";

import { keyboardOpen, opensKeyboard } from "./keyboard";

describe("opensKeyboard", () => {
  it("text fields and editable text open the keyboard", () => {
    expect(opensKeyboard({ tagName: "TEXTAREA" })).toBe(true);
    expect(opensKeyboard({ tagName: "INPUT", type: "text" })).toBe(true);
    expect(opensKeyboard({ tagName: "INPUT", type: "search" })).toBe(true);
    expect(opensKeyboard({ tagName: "INPUT" })).toBe(true);
    expect(opensKeyboard({ tagName: "DIV", isContentEditable: true })).toBe(true);
  });

  it("buttons, checkboxes, read-only fields and nothing do not", () => {
    expect(opensKeyboard(null)).toBe(false);
    expect(opensKeyboard({ tagName: "BUTTON" })).toBe(false);
    expect(opensKeyboard({ tagName: "INPUT", type: "checkbox" })).toBe(false);
    expect(opensKeyboard({ tagName: "INPUT", type: "file" })).toBe(false);
    expect(opensKeyboard({ tagName: "INPUT", type: "text", readOnly: true })).toBe(false);
    expect(opensKeyboard({ tagName: "SELECT" })).toBe(false);
  });
});

describe("keyboardOpen", () => {
  it("iPhone 14 with the keyboard up: the visible area is ~470 of 844 px", () => {
    expect(keyboardOpen(844, 470, 1, true)).toBe(true);
  });

  it("Safari's toolbars sliding in and out are not a keyboard", () => {
    expect(keyboardOpen(844, 760, 1, true)).toBe(false);
  });

  it("a short visible area without a typing field is not a keyboard", () => {
    expect(keyboardOpen(844, 470, 1, false)).toBe(false);
  });

  it("a pinch zoom shrinks the visible area but is not a keyboard", () => {
    expect(keyboardOpen(844, 422, 2, true)).toBe(false);
  });
});
