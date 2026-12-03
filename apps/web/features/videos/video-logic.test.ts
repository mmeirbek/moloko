import type { VideoProjectSummary } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { canShareFile, fromLocalInput, moveScene, stepNumber, toLocalInput, videoFileName, weekPlan } from "./video-logic";

const project = (id: string, planned: string | null): VideoProjectSummary => ({
  id,
  title: id,
  status: "scripted",
  hook: "",
  planned_for: planned,
  updated_at: "2026-12-03T00:00:00Z",
  poster_asset_id: null,
  render_status: null,
});

describe("weekPlan", () => {
  it("puts projects on their local day for the next seven days only", () => {
    const now = new Date(2026, 11, 3, 22, 0);
    const plan = weekPlan(
      [
        project("today-late", new Date(2026, 11, 3, 23, 30).toISOString()),
        project("tomorrow", new Date(2026, 11, 4, 9, 0).toISOString()),
        project("in-a-week", new Date(2026, 11, 10, 9, 0).toISOString()),
        project("yesterday", new Date(2026, 11, 2, 9, 0).toISOString()),
        project("unplanned", null),
      ],
      now,
    );
    expect(plan).toHaveLength(7);
    expect(plan[0]?.items.map((p) => p.id)).toEqual(["today-late"]);
    expect(plan[1]?.items.map((p) => p.id)).toEqual(["tomorrow"]);
    expect(plan.flatMap((d) => d.items.map((p) => p.id))).not.toContain("in-a-week");
  });
});

describe("helpers", () => {
  it("moves a scene and ignores moves past the ends", () => {
    expect(moveScene(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
    expect(moveScene(["a", "b"], 0, -1)).toEqual(["a", "b"]);
  });

  it("numbers the render steps and treats unknown ones as not started", () => {
    expect(stepNumber("words")).toBe(2);
    expect(stepNumber("")).toBe(0);
  });

  it("makes a safe file name for the share sheet", () => {
    expect(videoFileName('3 ошибки: "новичка"/ход?')).toBe("3-ошибки-новичка-ход.mp4");
    expect(videoFileName("  ")).toBe("moloko-video.mp4");
  });

  it("round-trips a datetime-local value", () => {
    const iso = fromLocalInput("2026-12-05T19:00");
    expect(iso).not.toBeNull();
    expect(toLocalInput(iso)).toBe("2026-12-05T19:00");
    expect(fromLocalInput("")).toBeNull();
  });

  it("only offers sharing when the browser can share this file", () => {
    const file = new File(["x"], "v.mp4", { type: "video/mp4" });
    expect(canShareFile(undefined, file)).toBe(false);
    expect(canShareFile({ share: async () => undefined } as Partial<Navigator>, file)).toBe(false);
    expect(
      canShareFile({ share: async () => undefined, canShare: () => true } as Partial<Navigator>, file),
    ).toBe(true);
    expect(
      canShareFile(
        {
          share: async () => undefined,
          canShare: () => {
            throw new TypeError("no files");
          },
        } as Partial<Navigator>,
        file,
      ),
    ).toBe(false);
  });
});
