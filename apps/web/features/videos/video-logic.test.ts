import type { VideoProjectSummary } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import {
  canShareFile,
  fromLocalInput,
  moveScene,
  renderPercent,
  renderProgress,
  scenePicture,
  stageStates,
  stepNumber,
  toLocalInput,
  videoFileName,
  weekPlan,
  withFoundPictures,
} from "./video-logic";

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

describe("studio pipeline", () => {
  const base = { scenes: 4, writing: false, voiceMode: "own", hasVoice: true, render: null };

  it("shows what is ready before any render", () => {
    expect(stageStates({ ...base, scenes: 0, hasVoice: false })).toMatchObject({ script: "waiting", voice: "waiting", done: "waiting" });
    expect(stageStates({ ...base, writing: true }).script).toBe("active");
    expect(stageStates({ ...base, voiceMode: "none" }).voice).toBe("skipped");
    expect(stageStates(base)).toMatchObject({ script: "done", voice: "done", words: "waiting" });
  });

  it("follows the render's step and marks where it failed", () => {
    expect(stageStates({ ...base, render: { status: "running", step: "stock" } })).toMatchObject({
      voice: "done",
      words: "done",
      stock: "active",
      render: "waiting",
      done: "waiting",
    });
    expect(stageStates({ ...base, render: { status: "failed", step: "words" } })).toMatchObject({
      voice: "done",
      words: "failed",
      stock: "waiting",
    });
    expect(stageStates({ ...base, render: { status: "failed", step: "" } }).render).toBe("failed");
    expect(stageStates({ ...base, render: { status: "completed", step: "" } }).done).toBe("done");
  });

  it("moves the bar only on real events", () => {
    expect(renderProgress({ status: "queued" }, 0, 3)).toBe(0);
    expect(renderProgress({ status: "running", step: "words" }, 0, 3)).toBe(0.25);
    expect(renderProgress({ status: "running", step: "stock" }, 3, 4)).toBeCloseTo(0.6875);
    expect(renderProgress({ status: "completed" }, 0, 0)).toBe(1);
    expect(renderProgress({ status: "running", step: "render", progress: 40 }, 0, 0)).toBe(0.85);
  });

  it("shows ffmpeg's percent only while the montage runs", () => {
    expect(renderPercent({ status: "running", step: "render", progress: 42 })).toBe(42);
    expect(renderPercent({ status: "running", step: "render", progress: null })).toBeNull();
    expect(renderPercent({ status: "running", step: "stock", progress: 42 })).toBeNull();
    expect(renderPercent({ status: "cancelled", step: "", progress: 42 })).toBeNull();
    expect(renderPercent(null)).toBeNull();
  });

  it("knows which scene is waiting for its picture", () => {
    const scene = { asset_id: null, visual_query: "chess clock" };
    expect(scenePicture(scene, false, true, "stock")).toBe("searching");
    expect(scenePicture(scene, false, true, "voice")).toBe("waiting");
    expect(scenePicture(scene, false, false, "stock")).toBe("plain");
    expect(scenePicture({ ...scene, asset_id: "a" }, true, true, "render")).toBe("ready");
    expect(scenePicture({ asset_id: null, visual_query: "" }, false, true, "stock")).toBe("plain");
  });
});

it("keeps the owner's unsaved edits when a render finds a picture", () => {
  const local = [
    { say: "мой текст", on_screen: "", visual_query: "a", asset_id: null },
    { say: "два", on_screen: "", visual_query: "b", asset_id: "mine" },
  ];
  const server = [
    { say: "старый", on_screen: "", visual_query: "a", asset_id: "found" },
    { say: "два", on_screen: "", visual_query: "b", asset_id: "other" },
  ];
  expect(withFoundPictures(local, server)).toEqual([
    { ...local[0], asset_id: "found" },
    local[1],
  ]);
});
