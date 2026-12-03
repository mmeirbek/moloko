import type { EpisodeOut, EpisodeUpdate } from "@moloko/shared-types";

/** What the owner can edit in an episode (strings straight from the form). */
export type EpisodeDraft = {
  title: string;
  what: string;
  happened_at: string;
  happened_until: string;
  feeling: string;
  outcome: string;
  status: EpisodeOut["status"];
};

export function draftOf(e: EpisodeOut): EpisodeDraft {
  return {
    title: e.title,
    what: e.what,
    happened_at: e.happened_at,
    happened_until: e.happened_until ?? "",
    feeling: e.feeling ?? "",
    outcome: e.outcome ?? "",
    status: e.status,
  };
}

/** The PATCH body: only what changed; an emptied optional field is sent as null. Pure: tested. */
export function episodePatch(e: EpisodeOut, d: EpisodeDraft): EpisodeUpdate {
  const out: EpisodeUpdate = {};
  const title = d.title.trim();
  const what = d.what.trim();
  if (title !== e.title) out.title = title;
  if (what !== e.what) out.what = what;
  if (d.happened_at !== e.happened_at) out.happened_at = d.happened_at;
  if (d.status !== e.status) out.status = d.status;
  const optional = { happened_until: d.happened_until, feeling: d.feeling.trim(), outcome: d.outcome.trim() };
  for (const key of ["happened_until", "feeling", "outcome"] as const) {
    const value = optional[key] || null;
    if (value !== (e[key] ?? null)) out[key] = value;
  }
  return out;
}

/** A calendar date from the API (YYYY-MM-DD) as a local Date, so it never shifts a day. */
export function localDay(iso: string): Date {
  const [y = 1970, m = 1, d = 1] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}
