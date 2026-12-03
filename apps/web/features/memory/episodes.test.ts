import type { EpisodeOut } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { draftOf, episodePatch, localDay } from "./episodes";

const episode: EpisodeOut = {
  id: "e1",
  conversation_id: null,
  title: "Interview",
  what: "Interview at Kaspi.",
  happened_at: "2026-12-05",
  happened_until: null,
  feeling: "nervous",
  valence: -1,
  outcome: null,
  status: "open",
  tags: [],
  source_message_id: null,
  created_by: "learned",
  created_at: "2026-12-03T10:00:00Z",
  updated_at: "2026-12-03T10:00:00Z",
};

describe("episode edits", () => {
  it("sends nothing when nothing changed", () => {
    expect(episodePatch(episode, draftOf(episode))).toEqual({});
  });
  it("sends only what changed, and an emptied field as null", () => {
    const draft = { ...draftOf(episode), feeling: "  ", outcome: " Got the offer ", status: "closed" as const };
    expect(episodePatch(episode, draft)).toEqual({ feeling: null, outcome: "Got the offer", status: "closed" });
  });
  it("reads a calendar date without shifting it by the time zone", () => {
    const day = localDay("2026-12-05");
    expect([day.getFullYear(), day.getMonth(), day.getDate()]).toEqual([2026, 11, 5]);
  });
});
