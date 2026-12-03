import type { FeedbackIn, FeedbackResult } from "@moloko/shared-types";

/** 👍/👎 under an answer: plain logic the component calls (tested in feedback.test.ts). */
export type Reason = NonNullable<FeedbackIn["reasons"]>[number];
export type Rating = 1 | -1;

const NEGATIVE: Reason[] = ["too_long", "too_short", "wrong", "tone", "pushy", "off_topic"];
const POSITIVE: Reason[] = ["good_format"];

/** The chips that fit a rating (the server rejects the others). */
export function reasonsFor(rating: Rating): Reason[] {
  return rating === 1 ? POSITIVE : NEGATIVE;
}

export function toggleReason(reasons: readonly Reason[], reason: Reason): Reason[] {
  return reasons.includes(reason) ? reasons.filter((r) => r !== reason) : [...reasons, reason];
}

/** A tap on a thumb: the same thumb again takes the rating back (null). */
export function nextRating(current: number | null | undefined, tapped: Rating): Rating | null {
  return current === tapped ? null : tapped;
}

/** What to tell the owner after the chips and note were saved. */
export function outcome(result: FeedbackResult): "rule" | "rejected" | "proposed" | "saved" {
  if (result.preference) return "rule";
  if (result.rule_rejected === "truth") return "rejected";
  if (result.proposed && result.proposed.length > 0) return "proposed";
  return "saved";
}
