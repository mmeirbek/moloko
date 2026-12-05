import { describe, expect, it } from "vitest";

import { soundsFinished } from "./end-of-turn";

describe("end of the owner's phrase", () => {
  it("is a phrase that ends in . ! or ?", () => {
    expect(soundsFinished("Какая завтра погода?")).toBe(true);
    expect(soundsFinished("Поставь будильник на семь.")).toBe(true);
    expect(soundsFinished("Hello, moloko!")).toBe(true);
  });

  it("is not a phrase without an end, trailing off, or stopping on a word that needs more", () => {
    expect(soundsFinished("Расскажи про погоду")).toBe(false);
    expect(soundsFinished("Я хотел спросить…")).toBe(false);
    expect(soundsFinished("Я хотел спросить...")).toBe(false);
    expect(soundsFinished("Мне нужно купить хлеб и.")).toBe(false);
    expect(soundsFinished("Это потому что.")).toBe(false);
    expect(soundsFinished("Давай поговорим про.")).toBe(false);
    expect(soundsFinished("I was thinking about the.")).toBe(false);
    expect(soundsFinished("  ")).toBe(false);
  });
});
