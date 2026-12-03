import type { VideoProjectSummary, VideoScene } from "@moloko/shared-types";

/** Calm speech, about 150 words a minute (the backend estimates the same way). */
export const WORDS_PER_SECOND = 2.5;
const SILENT_SCENE_SECONDS = 2;

export function estimateSeconds(scenes: Pick<VideoScene, "say">[]): number {
  let total = 0;
  for (const scene of scenes) {
    const words = (scene.say ?? "").split(/\s+/).filter(Boolean).length;
    total += words ? words / WORDS_PER_SECOND : SILENT_SCENE_SECONDS;
  }
  return Math.round(total);
}

/** The render's steps in order, for a progress line ("2 of 4"). */
export const RENDER_STEPS = ["voice", "words", "stock", "render"] as const;
export type RenderStep = (typeof RENDER_STEPS)[number];

export function stepNumber(step: string | null | undefined): number {
  const index = RENDER_STEPS.indexOf((step ?? "") as RenderStep);
  return index < 0 ? 0 : index + 1;
}

export const emptyScene = (): VideoScene => ({ say: "", on_screen: "", visual_query: "", asset_id: null });

export function moveScene<T>(items: T[], from: number, to: number): T[] {
  if (to < 0 || to >= items.length || from === to) return items;
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item as T);
  return next;
}

/** «Неделя»: the next seven days, each with the projects planned for it (local time). */
export function weekPlan(
  projects: VideoProjectSummary[],
  now: Date,
): { day: Date; items: VideoProjectSummary[] }[] {
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Array.from({ length: 7 }, (_, i) => {
    const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    const next = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1);
    const items = projects
      .filter((p) => {
        if (!p.planned_for) return false;
        const at = new Date(p.planned_for);
        return at >= day && at < next;
      })
      .sort((a, b) => String(a.planned_for).localeCompare(String(b.planned_for)));
    return { day, items };
  });
}

/** A file name for the share sheet / download: the title in plain characters + .mp4. */
export function videoFileName(title: string): string {
  const base = title
    .normalize("NFKC")
    .replace(/[\\/:*?"<>|\u0000-\u001f]+/g, " ")
    .trim()
    .replace(/\s+/g, "-")
    .slice(0, 60);
  return `${base || "moloko-video"}.mp4`;
}

/** Whether this device can hand a file to other apps (iOS share sheet → TikTok, Save Video). */
export function canShareFile(nav: Partial<Navigator> | undefined, file: File): boolean {
  if (!nav?.share || !nav.canShare) return false;
  try {
    return nav.canShare({ files: [file] });
  } catch {
    return false;
  }
}

/** `<input type="datetime-local">` value ↔ ISO with the device's offset. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}
