import { describe, expect, it } from "vitest";

import { openingName } from "./openings";

describe("opening names in Russian", () => {
  it("maps the family and known variations, keeps unknown parts", () => {
    expect(openingName("Sicilian Defense: Najdorf Variation")).toBe("Сицилианская защита: вариант Найдорфа");
    expect(openingName("Italian Game")).toBe("Итальянская партия");
    expect(openingName("French Defense: Rubinstein Variation")).toBe("Французская защита: Rubinstein Variation");
    expect(openingName("Some Rare Opening")).toBe("Some Rare Opening");
  });
});
