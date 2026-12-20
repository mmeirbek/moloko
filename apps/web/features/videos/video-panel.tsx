"use client";

import type { VideoProjectOut, VideoStudioStatus } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { FileDown, Loader2, Play, RotateCcw, Share2, Trash2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useErrorMessage } from "@/features/auth/use-error-message";
import {
  addVideoPost,
  cancelVideoRender,
  deleteVideoPost,
  fetchMediaBlob,
  mediaUrl,
  startVideoRender,
  videoKeys,
} from "@/lib/api/videos";
import { cn } from "@/lib/utils";

import { SceneStrip } from "./studio-pipeline";
import { canShareFile, videoFileName } from "./video-logic";

const PLATFORMS = ["tiktok", "youtube", "instagram"] as const;

/** TikTok's buttons and caption cover the bottom ~25 % and the right ~12 %: shown on demand. */
function SafeZone() {
  return (
    <div className="pointer-events-none absolute inset-0" aria-hidden>
      <div className="absolute inset-x-0 bottom-0 h-1/4 bg-red-500/25" />
      <div className="absolute top-0 right-0 bottom-1/4 w-[12%] bg-red-500/25" />
    </div>
  );
}

function Share({ project, assetId }: { project: VideoProjectOut; assetId: string }) {
  const t = useTranslations("videos.video");
  const toMessage = useErrorMessage();
  const [file, setFile] = useState<File | null>(null);
  // Safari wants the share sheet opened right after a tap: the file is fetched on the first
  // tap and shared on the second one.
  const prepare = useMutation({
    mutationFn: async () => {
      const blob = await fetchMediaBlob(assetId);
      return new File([blob], videoFileName(project.title), { type: "video/mp4" });
    },
    onSuccess: setFile,
  });
  const share = async () => {
    if (!file) return;
    try {
      await navigator.share({ files: [file], title: project.title });
    } catch {
      // cancelled by the owner
    }
  };
  const shareable = file && canShareFile(typeof navigator === "undefined" ? undefined : navigator, file);
  return (
    <>
      {file ? (
        shareable ? (
          <Button onClick={() => void share()} data-testid="share-video">
            <Share2 /> {t("shareNow")}
          </Button>
        ) : (
          <p className="text-sm text-muted-foreground">{t("noShare")}</p>
        )
      ) : (
        <Button onClick={() => prepare.mutate()} disabled={prepare.isPending} data-testid="prepare-share">
          {prepare.isPending ? <Loader2 className="animate-spin" /> : <Share2 />} {t("share")}
        </Button>
      )}
      {prepare.error && <p className="text-sm text-destructive">{toMessage(prepare.error).message}</p>}
    </>
  );
}

function Posts({ project, renderId }: { project: VideoProjectOut; renderId: string | null }) {
  const t = useTranslations("videos.video");
  const format = useFormatter();
  const uid = useId();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [platform, setPlatform] = useState<(typeof PLATFORMS)[number]>("tiktok");
  const [url, setUrl] = useState("");
  const refresh = () => void queryClient.invalidateQueries({ queryKey: videoKeys.project(project.id) });
  const add = useMutation({
    mutationFn: () => addVideoPost(project.id, { platform, url: url.trim(), render_id: renderId }),
    onSuccess: () => {
      setUrl("");
      refresh();
    },
  });
  const remove = useMutation({ mutationFn: deleteVideoPost, onSuccess: refresh });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate();
  };
  return (
    <div className="flex flex-col gap-2 border-t pt-3">
      <p className="text-sm font-medium">{t("posted")}</p>
      {project.posts.map((post) => (
        <div key={post.id} className="flex items-center justify-between gap-2 text-sm">
          <span className="min-w-0 truncate">
            {t(`platforms.${post.platform}`)} · {format.dateTime(new Date(post.posted_at), { dateStyle: "medium" })}
            {post.url && (
              <>
                {" · "}
                <a href={post.url} target="_blank" rel="noreferrer noopener" className="underline">
                  {t("link")}
                </a>
              </>
            )}
          </span>
          <Button size="icon" variant="ghost" onClick={() => remove.mutate(post.id)} aria-label={t("removePost")}>
            <Trash2 />
          </Button>
        </div>
      ))}
      <form onSubmit={submit} className="flex flex-wrap gap-2">
        <label htmlFor={`${uid}-platform`} className="sr-only">
          {t("platform")}
        </label>
        <select
          id={`${uid}-platform`}
          value={platform}
          onChange={(e) => setPlatform(e.target.value as (typeof PLATFORMS)[number])}
          className="h-9 rounded-lg bg-card px-2 text-base card-frame md:text-sm"
        >
          {PLATFORMS.map((p) => (
            <option key={p} value={p}>
              {t(`platforms.${p}`)}
            </option>
          ))}
        </select>
        <Input
          value={url}
          type="url"
          maxLength={1000}
          onChange={(e) => setUrl(e.target.value)}
          placeholder={t("urlPlaceholder")}
          aria-label={t("url")}
          className="min-w-0 flex-1 text-base md:text-sm"
        />
        <Button type="submit" variant="outline" disabled={add.isPending}>
          {t("markPosted")}
        </Button>
      </form>
      {(add.error ?? remove.error) && (
        <p className="text-sm text-destructive">{toMessage(add.error ?? remove.error).message}</p>
      )}
    </div>
  );
}

/** «Видео»: render, watch at 9:16, share to TikTok / save, mark where it was posted. */
export function VideoPanel({ project, status }: { project: VideoProjectOut; status: VideoStudioStatus | undefined }) {
  const t = useTranslations("videos.video");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [zone, setZone] = useState(false);
  const render = project.latest_render;
  const refresh = () => void queryClient.invalidateQueries({ queryKey: videoKeys.project(project.id) });
  const start = useMutation({ mutationFn: () => startVideoRender(project.id), onSuccess: refresh });
  const cancel = useMutation({ mutationFn: (id: string) => cancelVideoRender(id), onSuccess: refresh });
  const active = render?.status === "queued" || render?.status === "running";
  const output = render?.status === "completed" ? render.output_asset_id : null;
  const renderOn = status?.render ?? true;
  // The finished video is revealed with a flourish only when it finishes while the page is
  // open, not on every visit.
  const [seen, setSeen] = useState(render?.status);
  const [revealed, setRevealed] = useState(false);
  if (render?.status !== seen) {
    setSeen(render?.status);
    setRevealed(render?.status === "completed" && (seen === "running" || seen === "queued"));
  }

  return (
    <section className="flex flex-col gap-3" aria-label={t("title")}>
      {!renderOn && <p className="text-sm text-muted-foreground">{t("renderOff")}</p>}
      {renderOn && status && !status.word_timing && project.voice_mode !== "none" && (
        <p className="text-sm text-muted-foreground" data-testid="stt-off">
          {t("sttOff")}
        </p>
      )}
      {project.scenes.length > 0 && (active || !output) && (
        <SceneStrip project={project} stockOn={!!status?.stock_providers.length} />
      )}
      {active && render && (
        <div className="flex flex-wrap items-center justify-between gap-2" data-testid="render-progress">
          <p className="text-xs text-muted-foreground">{t("takesMinutes")}</p>
          <Button size="sm" variant="ghost" onClick={() => cancel.mutate(render.id)}>
            <X /> {t("cancel")}
          </Button>
        </div>
      )}
      {render?.status === "failed" && (
        <p role="alert" className="rounded-2xl bg-surface p-3 text-sm text-destructive card-frame" data-testid="render-failed">
          {t("failed", { reason: render.error ?? "?" })}
        </p>
      )}
      {output && (
        <div className="flex flex-col items-center gap-2">
          <div className={cn("relative", revealed && "studio-reveal")} data-testid="video-reveal" data-revealed={revealed}>
            {revealed && (
              <div
                className="studio-reveal-glow pointer-events-none absolute -inset-2 rounded-2xl bg-[conic-gradient(from_180deg,var(--color-sky),var(--color-grass),var(--color-primary),var(--color-sky))] opacity-0 blur-lg"
                aria-hidden
              />
            )}
            <div className="relative aspect-[9/16] h-[60vh] max-h-[640px] max-w-full overflow-hidden rounded-lg bg-black">
              <video
                key={output}
                src={mediaUrl(output)}
                poster={render?.poster_asset_id ? mediaUrl(render.poster_asset_id) : undefined}
                controls
                playsInline
                preload="metadata"
                className="size-full"
                data-testid="video-player"
              />
              {zone && <SafeZone />}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            <input type="checkbox" checked={zone} onChange={(e) => setZone(e.target.checked)} />
            {t("safeZone")}
          </label>
          <div className="flex flex-wrap justify-center gap-2">
            <Share project={project} assetId={output} />
            <Button asChild variant="outline">
              <a href={mediaUrl(output, true)} download>
                <FileDown /> {t("download")}
              </a>
            </Button>
          </div>
          {render?.captions_approx && (
            <p className="text-center text-sm text-amber-700 dark:text-amber-300" data-testid="captions-approx">
              {t("captionsApprox")}
            </p>
          )}
          <p className="text-center text-xs text-muted-foreground">{t("monetization")}</p>
          {project.voice?.source === "tts" && <p className="text-center text-xs text-muted-foreground">{t("aiLabel")}</p>}
        </div>
      )}
      {!active && renderOn && (
        <Button
          className="self-start"
          variant={output ? "outline" : "default"}
          disabled={start.isPending || !project.scenes.length}
          onClick={() => start.mutate()}
          data-testid="start-render"
        >
          {output || render ? <RotateCcw /> : <Play />} {output || render ? t("again") : t("render")}
        </Button>
      )}
      {(start.error ?? cancel.error) && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(start.error ?? cancel.error).message}
        </p>
      )}
      <Posts project={project} renderId={render?.id ?? null} />
    </section>
  );
}
