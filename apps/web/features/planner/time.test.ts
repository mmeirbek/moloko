import type { PlannerBlock } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { addDays, hm, isoWeekday, nextFree, parseQuickAdd, showsEnd, timelineRows, weekStart } from "./time";

const block = (start: number, duration: number, status: PlannerBlock["status"] = "planned"): PlannerBlock => ({
  id: `b${start}`,
  day: "2026-12-04",
  start_min: start,
  duration_min: duration,
  title: "x",
  category: "other",
  note: "",
  status,
  source: "owner",
  routine_id: null,
  done_at: null,
});

describe("planner time", () => {
  it("formats and walks days without the browser's zone", () => {
    expect(hm(0)).toBe("00:00");
    expect(hm(19 * 60 + 5)).toBe("19:05");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(weekStart("2026-12-06")).toBe("2026-11-30"); // Sunday → its Monday
    expect(weekStart("2026-11-30")).toBe("2026-11-30");
    expect(isoWeekday("2026-12-06")).toBe(7);
  });

  it("reads a quick-add line", () => {
    expect(parseQuickAdd("18:00 спортзал 1,5ч")).toEqual({
      title: "спортзал",
      start: 18 * 60,
      duration: 90,
      category: "sport",
    });
    expect(parseQuickAdd("шахматы 30 мин")).toMatchObject({ title: "шахматы", start: null, duration: 30, category: "chess" });
    expect(parseQuickAdd("7:30 Write the PR 45m")).toMatchObject({ start: 450, duration: 45, category: "coding" });
    expect(parseQuickAdd("снять видео для TikTok")).toMatchObject({ duration: 60, category: "tiktok" });
    expect(parseQuickAdd("   ")).toBeNull();
  });

  it("finds the next free slot", () => {
    const day = [block(9 * 60, 60), block(10 * 60, 30), block(12 * 60, 60, "skipped")];
    expect(nextFree(day, 9 * 60 + 10, 30)).toBe(10 * 60 + 30);
    expect(nextFree(day, 8 * 60, 60)).toBe(8 * 60);
    expect(nextFree(day, 11 * 60 + 50, 60)).toBe(12 * 60); // a skipped block is free time
    expect(nextFree([], 23 * 60 + 50, 60)).toBe(23 * 60); // never past midnight
  });

  it("orders the timeline with free time and now", () => {
    const rows = timelineRows([block(8 * 60, 60), block(11 * 60, 60), block(11 * 60 + 30, 30, "skipped")], [
      { schedule_id: "s", title: "news", start_min: 9 * 60, every_hours: null },
    ], 10 * 60);
    expect(rows.map((r) => `${r.kind}@${r.at}`)).toEqual([
      "block@480",
      "gap@540",
      "agent@540",
      "now@600",
      "block@660",
      "block@690",
    ]);
  });

  it("never writes a block's end above an earlier time, nor right above the next one", () => {
    const run = { schedule_id: "s", title: "news", start_min: 9 * 60 + 15, every_hours: null };
    const rows = timelineRows([block(9 * 60, 150), block(12 * 60 + 30, 45), block(13 * 60 + 30, 90), block(16 * 60, 60)], [run], null);
    const ends = rows.map((r, i) => (r.kind === "block" ? `${hm(r.at)}:${showsEnd(rows, i)}` : null)).filter(Boolean);
    // 09:00–11:30 holds the 09:15 run; 12:30–13:15 is followed by 13:30; 13:30–15:00 has an hour after it
    expect(ends).toEqual(["09:00:false", "12:30:false", "13:30:true", "16:00:true"]);
  });
});
