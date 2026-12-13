import { describe, expect, it } from "vitest";

import { outreachToSave } from "./outreach-save";

describe("outreachToSave", () => {
  it("keeps what the server changed while the form was open (Telegram linked meanwhile)", () => {
    const opened = { telegram: false, daily_cap: 3 };
    const edited = { ...opened, daily_cap: 20 };
    const latest = { telegram: true, daily_cap: 3 };
    expect(outreachToSave(opened, edited, latest)).toMatchObject({ telegram: true, daily_cap: 20 });
  });

  it("sends the owner's own change of a field the server also has", () => {
    expect(outreachToSave({ telegram: true }, { telegram: false }, { telegram: true })).toMatchObject({ telegram: false });
  });
});
