import { describe, expect, it } from "vitest";

import { withTaskFiles } from "./task-files";

const note = (paths: string) => `Files: ${paths}`;

describe("a message to a task with files", () => {
  it("names every file and sends only the photos as pictures", () => {
    const files = [
      { path: "inbox/IMG_1.jpg", content_type: "image/jpeg" }, // an iPhone photo's JPEG copy
      { path: "inbox/plan.pdf", content_type: "application/pdf" },
      { path: "inbox/screen.png", content_type: "image/png" },
      { path: "inbox/IMG_2.HEIC", content_type: "image/heic" }, // could not be decoded
      { path: "inbox/logo.svg", content_type: "image/svg+xml" },
    ];
    const out = withTaskFiles("Сверстай так же", files, note);
    expect(out.pictures).toEqual(["inbox/IMG_1.jpg", "inbox/screen.png"]);
    expect(out.body).toBe("Сверстай так же\n\nFiles: inbox/IMG_1.jpg, inbox/plan.pdf, inbox/screen.png, inbox/IMG_2.HEIC, inbox/logo.svg");
  });

  it("a photo alone is a message too; no files leave the text as it is", () => {
    expect(withTaskFiles("", [{ path: "inbox/a.png", content_type: "image/png" }], note)).toEqual({ body: "Files: inbox/a.png", pictures: ["inbox/a.png"] });
    expect(withTaskFiles("Привет", [], note)).toEqual({ body: "Привет", pictures: [] });
  });
});
