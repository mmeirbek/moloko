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

/** The studio's visible pipeline: what the owner sees happen, in order. */
export const STAGES = ["script", "voice", "words", "stock", "render", "done"] as const;
export type Stage = (typeof STAGES)[number];
export type StageState = "waiting" | "active" | "done" | "failed" | "skipped";

export interface PipelineInput {
  scenes: number;
  writing: boolean;
  voiceMode: string;
  hasVoice: boolean;
  render: { status: string; step?: string | null } | null | undefined;
}

/** Each stage's state, only from what the API says (the render row is the truth). */
export function stageStates(input: PipelineInput): Record<Stage, StageState> {
  const out = Object.fromEntries(STAGES.map((s) => [s, "waiting"])) as Record<Stage, StageState>;
  out.script = input.writing ? "active" : input.scenes > 0 ? "done" : "waiting";
  const voiceSkipped = input.voiceMode === "none";
  const render = input.render;
  if (render?.status === "completed") {
    for (const s of STAGES) if (s !== "script") out[s] = "done";
    if (voiceSkipped) out.voice = "skipped";
    return out;
  }
  if (render && (render.status === "running" || render.status === "failed")) {
    const at = render.step && RENDER_STEPS.includes(render.step as RenderStep) ? (render.step as RenderStep) : null;
    // a failed render from before steps were kept: the montage is the safest guess
    const current = at ?? (render.status === "failed" ? "render" : "voice");
    const index = RENDER_STEPS.indexOf(current);
    RENDER_STEPS.forEach((s, i) => {
      out[s] = i < index ? "done" : i === index ? (render.status === "failed" ? "failed" : "active") : "waiting";
    });
    if (voiceSkipped && out.voice === "done") out.voice = "skipped";
    return out;
  }
  // idle (no render, queued, cancelled): what is ready before the montage
  out.voice = voiceSkipped ? "skipped" : input.hasVoice ? "done" : "waiting";
  return out;
}

type RenderState = { status: string; step?: string | null; progress?: number | null };

/** ffmpeg's own percent (0–100), only while the montage step runs and has reported one. */
export function renderPercent(render: RenderState | null | undefined): number | null {
  if (render?.status !== "running" || render.step !== "render") return null;
  return render.progress ?? null;
}

/** 0…1 for the progress bar: finished render steps, plus the share of scenes that already
 *  have their picture while clips are being found, plus ffmpeg's percent during the montage. */
export function renderProgress(
  render: RenderState | null | undefined,
  scenesWithPicture: number,
  scenesWanting: number,
): number {
  if (!render) return 0;
  if (render.status === "completed") return 1;
  if (render.status !== "running") return 0;
  const index = Math.max(0, RENDER_STEPS.indexOf((render.step ?? "voice") as RenderStep));
  const within =
    render.step === "stock" && scenesWanting > 0
      ? Math.min(1, scenesWithPicture / scenesWanting)
      : (renderPercent(render) ?? 0) / 100;
  return (index + within) / RENDER_STEPS.length;
}

export type ScenePicture = "ready" | "searching" | "waiting" | "plain";

/** One scene card: its picture is there, is being found right now, will be found, or the
 *  scene renders on a colour background. */
export function scenePicture(
  scene: Pick<VideoScene, "asset_id" | "visual_query">,
  hasAsset: boolean,
  stockOn: boolean,
  renderStep: string | null,
): ScenePicture {
  if (scene.asset_id && hasAsset) return "ready";
  if (!stockOn || !(scene.visual_query ?? "").trim()) return "plain";
  if (renderStep === "stock") return "searching";
  return renderStep === "voice" || renderStep === "words" ? "waiting" : "plain";
}

/** The owner's unsaved scenes, plus the pictures the server put on scenes that had none (a
 *  render saves each found clip at once). Nothing the owner typed is replaced. */
export function withFoundPictures(local: VideoScene[], server: VideoScene[]): VideoScene[] {
  return local.map((scene, i) => {
    const found = server[i]?.asset_id;
    return !scene.asset_id && found ? { ...scene, asset_id: found } : scene;
  });
}
