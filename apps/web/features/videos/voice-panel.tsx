"use client";

import type { VideoProjectOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRef } from "react";

import { Check, Mic, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { clock } from "@/features/voice/mic-button";
import { mediaUrl, updateVideoProject, uploadVideoMedia, videoKeys } from "@/lib/api/videos";
import { cn } from "@/lib/utils";

import { useRecorder, type Recording } from "./use-recorder";

const MODES = ["own", "tts", "none"] as const;

/** «Голос»: the owner's own recording (the default — originality), a synthesized draft, or none. */
export function VoicePanel({ project }: { project: VideoProjectOut }) {
  const t = useTranslations("videos.voice");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const file = useRef<HTMLInputElement>(null);
  const set = (out: VideoProjectOut) => queryClient.setQueryData(videoKeys.project(project.id), out);
  const mode = useMutation({
    mutationFn: (voice_mode: (typeof MODES)[number]) => updateVideoProject(project.id, { voice_mode }),
    onSuccess: set,
  });
  const upload = useMutation({
    mutationFn: ({ blob, filename }: { blob: Blob; filename: string }) =>
      uploadVideoMedia(project.id, "voice", blob, filename),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: videoKeys.project(project.id) }),
  });
  const recorder = useRecorder((rec: Recording) => upload.mutate(rec));
  const recording = recorder.state === "recording";
  const error = mode.error ?? upload.error;
  const lines = project.scenes.map((s) => s.say?.trim()).filter(Boolean);

  return (
    <section className="flex flex-col gap-3" aria-label={t("title")}>
      <div className="flex gap-1" role="radiogroup" aria-label={t("modeLabel")}>
        {MODES.map((m) => (
          <Button
            key={m}
            role="radio"
            aria-checked={project.voice_mode === m}
            size="sm"
            variant={project.voice_mode === m ? "outline" : "ghost"}
            disabled={mode.isPending || recording}
            onClick={() => mode.mutate(m)}
          >
            {t(`modes.${m}`)}
          </Button>
        ))}
      </div>
      <p className="text-sm text-muted-foreground">{t(`hints.${project.voice_mode}`)}</p>

      {project.voice_mode === "own" && (
        <>
          {project.voice && !recording && (
            <div className="flex flex-col gap-1">
              <p className="text-xs text-muted-foreground">
                {t("current", { seconds: Math.round(project.voice.duration_s ?? 0) })}
                {project.voice.source === "tts" && ` · ${t("synthesized")}`}
              </p>
              <audio controls preload="metadata" src={mediaUrl(project.voice.id)} className="w-full" />
            </div>
          )}
          {recording && lines.length > 0 && (
            <div
              className="max-h-[45vh] overflow-y-auto rounded-2xl bg-surface p-4 text-lg leading-relaxed pixel-frame"
              data-testid="teleprompter"
            >
              {lines.map((line, i) => (
                <p key={i} className="mb-3">
                  {line}
                </p>
              ))}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            {recording ? (
              <>
                <span className={cn("font-mono text-sm tabular-nums")} aria-live="polite">
                  ● {clock(recorder.seconds)}
                </span>
                <Button onClick={recorder.stop} data-testid="voice-done">
                  <Check /> {t("done")}
                </Button>
                <Button variant="ghost" onClick={recorder.cancel}>
                  <X /> {t("cancel")}
                </Button>
              </>
            ) : (
              <>
                <Button onClick={() => void recorder.start()} disabled={upload.isPending} data-testid="voice-record">
                  <Mic /> {project.voice ? t("again") : t("record")}
                </Button>
                <input
                  ref={file}
                  type="file"
                  accept="audio/*,video/*"
                  className="hidden"
                  onChange={(e) => {
                    const picked = e.target.files?.[0];
                    if (picked) upload.mutate({ blob: picked, filename: picked.name });
                    e.target.value = "";
                  }}
                />
                <Button variant="outline" onClick={() => file.current?.click()} disabled={upload.isPending}>
                  {t("uploadFile")}
                </Button>
              </>
            )}
          </div>
          {upload.isPending && <p className="text-sm text-muted-foreground">{t("uploading")}</p>}
          {recorder.error && (
            <p role="alert" className="text-sm text-destructive">
              {t(`errors.${recorder.error === "denied" ? "denied" : "unsupported"}`)}
            </p>
          )}
          {!lines.length && <p className="text-sm text-muted-foreground">{t("noScript")}</p>}
        </>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </section>
  );
}
