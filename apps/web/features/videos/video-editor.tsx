"use client";

import type { VideoProjectOut, VideoProjectUpdate } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { ArrowLeft, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { deleteVideoProject, getStudioStatus, getVideoProject, updateVideoProject, videoKeys } from "@/lib/api/videos";
import { cn } from "@/lib/utils";

import { ScriptPanel } from "./script-panel";
import { StudioStages } from "./studio-pipeline";
import { fromLocalInput, toLocalInput } from "./video-logic";
import { VideoPanel } from "./video-panel";
import { VoicePanel } from "./voice-panel";

const TABS = ["script", "voice", "video"] as const;
type Tab = (typeof TABS)[number];

function Details({ project }: { project: VideoProjectOut }) {
  const t = useTranslations("videos");
  const uid = useId();
  const router = useRouter();
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(project.title);
  const [idea, setIdea] = useState(project.idea);
  const patch = useMutation({
    mutationFn: (body: VideoProjectUpdate) => updateVideoProject(project.id, body),
    onSuccess: (out) => {
      queryClient.setQueryData(videoKeys.project(project.id), out);
      void queryClient.invalidateQueries({ queryKey: videoKeys.lists });
    },
  });
  const remove = useMutation({
    mutationFn: () => deleteVideoProject(project.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: videoKeys.all });
      router.push("/videos");
    },
  });
  const archived = project.status === "archived";
  return (
    <details className="bg-card p-3 pixel-frame">
      <summary className="cursor-pointer text-sm font-medium">{t("details")}</summary>
      <div className="mt-3 flex flex-col gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-title`}>{t("titleLabel")}</Label>
          <Input
            id={`${uid}-title`}
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
            onBlur={() => title.trim() && title !== project.title && patch.mutate({ title: title.trim() })}
            className="text-base md:text-sm"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-idea`}>{t("ideaLabel")}</Label>
          <textarea
            id={`${uid}-idea`}
            rows={3}
            value={idea}
            maxLength={4000}
            onChange={(e) => setIdea(e.target.value)}
            onBlur={() => idea !== project.idea && patch.mutate({ idea })}
            className="w-full bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-planned`}>{t("plannedLabel")}</Label>
          <Input
            id={`${uid}-planned`}
            type="datetime-local"
            defaultValue={toLocalInput(project.planned_for)}
            onChange={(e) => {
              const iso = fromLocalInput(e.target.value);
              patch.mutate(iso ? { planned_for: iso } : { clear_planned_for: true });
            }}
            className="text-base md:text-sm"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => patch.mutate({ status: archived ? "scripted" : "archived" })}
          >
            {archived ? t("restore") : t("archive")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={async () => {
              if (await confirm({ title: t("deleteConfirm"), destructive: true })) remove.mutate();
            }}
          >
            <Trash2 /> {t("delete")}
          </Button>
        </div>
        {(patch.error ?? remove.error) && (
          <p role="alert" className="text-sm text-destructive">
            {toMessage(patch.error ?? remove.error).message}
          </p>
        )}
      </div>
    </details>
  );
}

/** /videos/[id]: three tabs on a phone, three columns on a wide screen. */
export function VideoEditor({ projectId }: { projectId: string }) {
  const t = useTranslations("videos");
  const [tab, setTab] = useState<Tab>("script");
  const status = useQuery({ queryKey: videoKeys.status, queryFn: ({ signal }) => getStudioStatus(signal) });
  const project = useQuery({
    queryKey: videoKeys.project(projectId),
    queryFn: ({ signal }) => getVideoProject(projectId, signal),
  });
  if (project.isPending) return <LoadingState />;
  if (project.error) return <ErrorState error={project.error} onRetry={() => void project.refetch()} />;
  const data = project.data;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <Button asChild variant="ghost" size="icon" aria-label={t("back")}>
          <Link href="/videos">
            <ArrowLeft />
          </Link>
        </Button>
        <div className="min-w-0">
          <h1 className="truncate text-lg font-semibold">{data.title}</h1>
          <p className="text-xs text-muted-foreground">{t(`status.${data.status}`)}</p>
        </div>
      </div>
      <Details key={data.id} project={data} />
      <StudioStages project={data} />
      <div className="flex gap-1 lg:hidden" role="tablist" aria-label={t("tabsLabel")}>
        {TABS.map((name) => (
          <Button
            key={name}
            role="tab"
            aria-selected={tab === name}
            size="sm"
            variant={tab === name ? "outline" : "ghost"}
            className="flex-1"
            onClick={() => setTab(name)}
          >
            {t(`tabs.${name}`)}
          </Button>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        {TABS.map((name) => (
          <div key={name} className={cn("flex-col gap-2", tab === name ? "flex" : "hidden", "lg:flex")}>
            <h2 className="hidden text-sm font-semibold lg:block">{t(`tabs.${name}`)}</h2>
            {name === "script" && <ScriptPanel project={data} status={status.data} />}
            {name === "voice" && <VoicePanel project={data} />}
            {name === "video" && <VideoPanel project={data} status={status.data} />}
          </div>
        ))}
      </div>
    </div>
  );
}
