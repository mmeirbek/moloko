import { describe, expect, it } from "vitest";

import { zoneToAdopt } from "./time-zone";

describe("zoneToAdopt", () => {
  it("takes the device's zone while the server has the default UTC", () => {
    expect(zoneToAdopt({ timezone: "UTC" }, "Asia/Almaty")).toBe("Asia/Almaty");
    expect(zoneToAdopt({}, "Asia/Almaty")).toBe("Asia/Almaty");
  });

  it("never replaces a zone the owner chose, even UTC", () => {
    expect(zoneToAdopt({ timezone: "UTC", timezone_chosen: true }, "Asia/Almaty")).toBeNull();
    expect(zoneToAdopt({ timezone: "Europe/Berlin" }, "Asia/Almaty")).toBeNull();
  });

  it("does nothing when the device is on UTC too", () => {
    expect(zoneToAdopt({ timezone: "UTC" }, "UTC")).toBeNull();
    expect(zoneToAdopt({ timezone: "UTC" }, "")).toBeNull();
  });
});
