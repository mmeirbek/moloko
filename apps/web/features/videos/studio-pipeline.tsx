"use client";

import "./studio.css";

import type { VideoAssetOut, VideoProjectOut } from "@moloko/shared-types";
import { useIsMutating } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import {
  AlertTriangle,
  AudioLines,
  Check,
  Clapperboard,
  FileText,
  Mic,
  Minus,
  Play,
  Search,
  type IconComponent,
} from "@/components/icons";
import { mediaUrl, videoKeys } from "@/lib/api/videos";
import { cn } from "@/lib/utils";

import {
  RENDER_STEPS,
  renderPercent,
  renderProgress,
  scenePicture,
  stageStates,
  STAGES,
  type Stage,
  type StageState,
} from "./video-logic";

const ICONS: Record<Stage, IconComponent> = {
  script: FileText,
  voice: Mic,
  words: AudioLines,
  stock: Search,
  render: Clapperboard,
  done: Play,
};

/** Whether moloko is writing this project's script right now (the script panel's mutation). */
export function useWriting(projectId: string): boolean {
  return useIsMutating({ mutationKey: videoKeys.write(projectId) }) > 0;
}

function scenesWithPicture(project: VideoProjectOut): { have: number; want: number } {
  const ids = new Set(project.assets.map((a) => a.id));
  let have = 0;
  let want = 0;
  for (const s of project.scenes) {
    const has = !!s.asset_id && ids.has(s.asset_id);
    if (has || (s.visual_query ?? "").trim()) want += 1;
    if (has) have += 1;
  }
  return { have, want };
}

function Dot({ stage, state }: { stage: Stage; state: StageState }) {
  const Icon = state === "done" ? Check : state === "failed" ? AlertTriangle : state === "skipped" ? Minus : ICONS[stage];
  return (
    <span
      className={cn(
        "relative flex size-8 items-center justify-center rounded-full transition-colors duration-300",
        state === "done" && "bg-grass text-white dark:text-background",
        state === "active" && "studio-ring bg-sky text-white dark:text-background",
        state === "failed" && "bg-destructive text-destructive-foreground",
        (state === "waiting" || state === "skipped") && "bg-muted text-muted-foreground",
      )}
    >
      <Icon className={cn("size-4", state === "done" && "studio-pop")} aria-hidden key={state} />
    </span>
  );
}

/** Which panel works on a stage: the strip is the editor's only navigation (owner, 2026-12-05). */
export const STAGE_TAB: Record<Stage, "script" | "voice" | "video"> = {
  script: "script",
  voice: "voice",
  words: "voice",
  stock: "video",
  render: "video",
  done: "video",
};

/** The stages of making a video, with live state from the project and its latest render. A tap
 *  on a stage opens the panel that does it (on a phone the panels are one at a time). */
export function StudioStages({
  project,
  tab,
  onPick,
}: {
  project: VideoProjectOut;
  tab?: "script" | "voice" | "video";
  onPick?: (tab: "script" | "voice" | "video") => void;
}) {
  const t = useTranslations("videos.studio");
  const writing = useWriting(project.id);
  const render = project.latest_render;
  const states = stageStates({
    scenes: project.scenes.length,
    writing,
    voiceMode: project.voice_mode,
    hasVoice: !!project.voice,
    render,
  });
  const { have, want } = scenesWithPicture(project);
  const active = render?.status === "running" || render?.status === "queued";
  const progress = renderProgress(render, have, want);
  const percent = renderPercent(render);
  const step = render?.step && (RENDER_STEPS as readonly string[]).includes(render.step) ? render.step : null;
  const line = writing
    ? t("now.writing")
    : render?.status === "queued"
      ? t("now.queued")
      : render?.status === "running"
        ? step === "stock"
          ? t("now.stock", { have, want })
          : percent !== null
            ? t("now.renderPercent", { percent })
            : t(`now.${(step ?? "voice") as "voice" | "words" | "render"}`)
        : render?.status === "failed"
          ? t("now.failed", { stage: t(`stages.${(step ?? "render") as Stage}`) })
          : render?.status === "completed"
            ? t("now.completed")
            : t("now.idle");
  return (
    <section className="flex flex-col gap-3 rounded-2xl bg-surface p-3 pixel-frame" aria-label={t("title")} data-testid="studio-stages">
      <ol className="grid grid-cols-3 gap-y-3 sm:grid-cols-6">
        {STAGES.map((stage, i) => {
          const state = states[stage];
          const next = STAGES[i + 1];
          return (
            <li key={stage} className="relative" data-stage={stage} data-state={state}>
              {next && (
                <span className="absolute top-4 left-1/2 hidden h-0.5 w-full -translate-y-1/2 overflow-hidden bg-muted sm:block" aria-hidden>
                  <span
                    className={cn(
                      "studio-bar block h-full origin-left bg-grass",
                      state === "done" || state === "skipped" ? "scale-x-100" : "scale-x-0",
                    )}
                  />
                </span>
              )}
              <button
                type="button"
                onClick={() => onPick?.(STAGE_TAB[stage])}
                aria-current={tab === STAGE_TAB[stage] ? "step" : undefined}
                className={cn(
                  "relative flex min-h-11 w-full flex-col items-center gap-1.5 rounded-lg pb-1 outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  tab === STAGE_TAB[stage] && "max-lg:bg-accent/60",
                )}
                data-testid={`stage-${stage}`}
              >
                <Dot stage={stage} state={state} />
                <span
                  className={cn(
                    "text-center text-[11px] leading-tight sm:text-xs",
                    state === "active" ? "font-semibold text-foreground" : "text-muted-foreground",
                    state === "failed" && "font-semibold text-destructive",
                  )}
                >
                  {t(`stages.${stage}`)}
                  {stage === "render" && percent !== null && <span className="tabular-nums"> {percent}%</span>}
                </span>
                <span className="sr-only">{t(`states.${state}`)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <div className="flex flex-col gap-1.5" aria-live="polite">
        <p className={cn("text-sm", render?.status === "failed" ? "text-destructive" : "text-muted-foreground")}>{line}</p>
        {(active || render?.status === "completed") && (
          <div
            className={cn("relative h-1.5 overflow-hidden rounded-full bg-muted", step === "render" && active && "studio-running")}
            role="progressbar"
            aria-label={t("progress")}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(progress * 100)}
          >
            <span
              className="studio-bar absolute inset-0 origin-left rounded-full bg-sky"
              style={{ transform: `scaleX(${progress})` }}
            />
          </div>
        )}
      </div>
    </section>
  );
}

function Picture({ asset }: { asset: VideoAssetOut }) {
  const src = mediaUrl(asset.id);
  return asset.kind === "image" ? (
    // eslint-disable-next-line @next/next/no-img-element -- an authenticated media URL
    <img src={src} alt="" className="studio-pop size-full object-cover" />
  ) : (
    <video src={`${src}#t=0.5`} muted playsInline preload="metadata" className="studio-pop size-full object-cover" />
  );
}

/** The storyboard: one 9:16 card per scene; a card shimmers while its footage is found and
 *  fills in the moment the server saves it. */
export function SceneStrip({ project, stockOn }: { project: VideoProjectOut; stockOn: boolean }) {
  const t = useTranslations("videos.studio");
  const assets = new Map(project.assets.map((a) => [a.id, a]));
  const render = project.latest_render;
  const step = render?.status === "running" ? (render.step ?? "voice") : null;
  const montage = step === "render";
  return (
    <ol className="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-3" aria-label={t("storyboard")} data-testid="scene-strip">
      {project.scenes.map((scene, i) => {
        const asset = scene.asset_id ? assets.get(scene.asset_id) : undefined;
        const picture = scenePicture(scene, !!asset, stockOn, step);
        return (
          <li
            key={i}
            className={cn(
              "studio-rise relative aspect-[9/16] overflow-hidden rounded-lg",
              picture === "ready" ? "bg-black" : picture === "plain" ? "bg-muted" : "studio-placeholder",
              (picture === "searching" || montage) && "studio-sheen",
            )}
            style={{ animationDelay: `${i * 60}ms` }}
            data-picture={picture}
          >
            {asset && <Picture key={asset.id} asset={asset} />}
            <span className="absolute top-1.5 left-1.5 rounded-md bg-black/55 px-1.5 text-[11px] font-semibold text-white">
              {i + 1}
            </span>
            {picture === "searching" && (
              <span className="absolute inset-x-0 top-1/2 flex -translate-y-1/2 flex-col items-center gap-1 text-[11px] text-muted-foreground">
                <Search className="size-4" aria-hidden />
                {t("finding")}
              </span>
            )}
            {scene.on_screen && (
              <span
                className={cn(
                  "absolute inset-x-1.5 bottom-1.5 line-clamp-3 text-[11px] leading-tight font-bold",
                  picture === "ready" ? "text-white [text-shadow:0_1px_2px_rgb(0_0_0/0.8)]" : "text-foreground",
                )}
              >
                {scene.on_screen}
              </span>
            )}
            <span className="sr-only">{t(`picture.${picture}`)}</span>
          </li>
        );
      })}
    </ol>
  );
}
