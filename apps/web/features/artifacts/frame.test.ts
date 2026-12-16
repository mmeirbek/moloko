import { describe, expect, it } from "vitest";

import { artifactFrameProps } from "./frame";

describe("the artifact frame", () => {
  it("runs the page's scripts in an opaque origin that cannot leave the frame", () => {
    const props = artifactFrameProps("a1", 3, "Chart");
    const tokens = props.sandbox.split(/\s+/);
    expect(tokens).toEqual(["allow-scripts"]);
    for (const risky of ["allow-same-origin", "allow-top-navigation", "allow-popups", "allow-forms"]) {
      expect(tokens).not.toContain(risky);
    }
    expect(props.src).toBe("/api/v1/artifacts/a1/versions/3/view");
    expect(props.referrerPolicy).toBe("no-referrer");
  });
});
