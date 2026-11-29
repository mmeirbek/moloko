import { describe, expect, it } from "vitest";

import { languageOf } from "./read-aloud";

describe("read aloud", () => {
  it("guesses the language for the device's voice", () => {
    expect(languageOf("Привет! Как дела?")).toBe("ru-RU");
    expect(languageOf("こんにちは")).toBe("ja-JP");
    expect(languageOf("你好")).toBe("zh-CN");
    expect(languageOf("Hello")).toBe("en-US");
  });
});
