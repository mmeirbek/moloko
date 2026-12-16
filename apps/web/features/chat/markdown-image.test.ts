import { describe, expect, it } from "vitest";

import { webLink, workspacePicture } from "./markdown-image";

describe("workspacePicture", () => {
  it("takes pictures in the task's folder", () => {
    expect(workspacePicture("screenshots/a.png")).toBe("screenshots/a.png");
    expect(workspacePicture("./chart.JPG")).toBe("chart.JPG");
    expect(workspacePicture("/workspace/out/plot%20one.webp")).toBe(
      "out/plot one.webp",
    );
  });

  it("refuses anything that would load from elsewhere or leave the folder", () => {
    for (const src of [
      "https://evil.example/x.png?q=secret",
      "//evil.example/x.png",
      "data:image/png;base64,AAAA",
      "javascript:alert(1)//.png",
      "../secret.png",
      "a/../../b.png",
      "/etc/x.png",
      "a\\b.png",
      "notes.txt",
      "logo.svg",
      "",
      undefined,
    ]) {
      expect(workspacePicture(src)).toBeNull();
    }
  });
});

describe("webLink", () => {
  it("turns only http(s) addresses into links", () => {
    expect(webLink("https://example.org/a.png")).toBe(
      "https://example.org/a.png",
    );
    expect(webLink("javascript:alert(1)")).toBeNull();
    expect(webLink("a.png")).toBeNull();
  });
});
