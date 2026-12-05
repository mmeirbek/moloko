import { describe, expect, it } from "vitest";

import { openingName } from "./openings";

describe("opening names in Russian", () => {
  it("maps the family and known variations, keeps unknown parts", () => {
    expect(openingName("Sicilian Defense: Najdorf Variation", "ru")).toBe("Сицилианская защита: вариант Найдорфа");
    expect(openingName("Italian Game", "ru")).toBe("Итальянская партия");
    expect(openingName("French Defense: Rubinstein Variation", "ru")).toBe("Французская защита: Rubinstein Variation");
    expect(openingName("Some Rare Opening", "ru")).toBe("Some Rare Opening");
    expect(openingName("Italian Game", "en")).toBe("Italian Game");
  });
});
