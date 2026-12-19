"use client";

import type { VideoProjectSummary } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useNow, useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { Clapperboard, Plus } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { EmptyState } from "@/features/mascot/empty-state";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { createVideoProject, getStudioStatus, listVideoProjects, mediaUrl, videoKeys } from "@/lib/api/videos";
import { cn } from "@/lib/utils";

import { weekPlan } from "./video-logic";

const textareaClass = "w-full bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken";

function NewProject({ onDone }: { onDone: () => void }) {
  const t = useTranslations("videos");
  const uid = useId();
  const router = useRouter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [idea, setIdea] = useState("");
  const create = useMutation({
    mutationFn: () => createVideoProject({ title: title.trim(), idea: idea.trim() }),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: videoKeys.all });
      onDone();
      router.push(`/videos/${project.id}`);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (title.trim()) create.mutate();
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 rounded-2xl bg-surface p-4 pixel-frame" data-testid="new-video">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("titleLabel")}</Label>
        <Input
          id={`${uid}-title`}
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          placeholder={t("titlePlaceholder")}
          className="text-base md:text-sm"
          autoFocus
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
          placeholder={t("ideaPlaceholder")}
          className={textareaClass}
        />
      </div>
      {create.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(create.error).message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={!title.trim() || create.isPending}>
          {t("create")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

function ProjectCard({ project }: { project: VideoProjectSummary }) {
  const t = useTranslations("videos");
  const format = useFormatter();
  return (
    <li>
      <Link
        href={`/videos/${project.id}`}
        className="flex gap-3 rounded-2xl bg-surface p-3 pixel-frame hover:bg-accent"
        data-testid="video-card"
      >
        <div className="flex aspect-[9/16] w-16 shrink-0 items-center justify-center overflow-hidden rounded-md bg-muted">
          {project.poster_asset_id ? (
            // eslint-disable-next-line @next/next/no-img-element -- an authenticated media URL, not a static asset
            <img src={mediaUrl(project.poster_asset_id)} alt="" className="size-full object-cover" loading="lazy" />
          ) : (
            <Clapperboard className="size-5 text-muted-foreground" aria-hidden />
          )}
        </div>
        <div className="flex min-w-0 flex-col gap-1">
          <p className="truncate font-medium">{project.title}</p>
          {project.hook && <p className="line-clamp-2 text-sm text-muted-foreground">{project.hook}</p>}
          <p className="text-xs text-muted-foreground">
            {t(`status.${project.status}`)}
            {project.render_status && project.render_status !== "completed" && (
              <> · {t(`render.status.${project.render_status}`)}</>
            )}
            {project.planned_for && (
              <> · {format.dateTime(new Date(project.planned_for), { dateStyle: "medium", timeStyle: "short" })}</>
            )}
          </p>
        </div>
      </Link>
    </li>
  );
}

function Week({ projects }: { projects: VideoProjectSummary[] }) {
  const t = useTranslations("videos");
  const format = useFormatter();
  const now = useNow({ updateInterval: 60_000 });
  return (
    <ol className="flex flex-col gap-3" data-testid="video-week">
      {weekPlan(projects, now).map(({ day, items }) => (
        <li key={day.toISOString()} className="flex flex-col gap-2">
          <p className="text-sm font-medium">{format.dateTime(day, { weekday: "long", day: "numeric", month: "long" })}</p>
          {items.length ? (
            <ul className="flex flex-col gap-2">
              {items.map((p) => (
                <ProjectCard key={p.id} project={p} />
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{t("weekEmpty")}</p>
          )}
        </li>
      ))}
    </ol>
  );
}

/** /videos: the projects as cards (poster, status, planned date), or the coming week. */
export function VideosView() {
  const t = useTranslations("videos");
  const [adding, setAdding] = useState(false);
  const [view, setView] = useState<"all" | "week" | "archived">("all");
  const status = useQuery({ queryKey: videoKeys.status, queryFn: ({ signal }) => getStudioStatus(signal) });
  const archived = view === "archived";
  const projects = useQuery({
    queryKey: videoKeys.list(archived),
    queryFn: ({ signal }) => listVideoProjects(archived, signal),
  });
  return (
    <div className="flex flex-col gap-4">
      {status.data && !status.data.render && (
        <p className="rounded-2xl bg-surface p-3 text-sm text-muted-foreground pixel-frame" data-testid="render-off">
          {t("renderOff")}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1" role="tablist" aria-label={t("viewLabel")}>
          {(["all", "week", "archived"] as const).map((v) => (
            <Button
              key={v}
              role="tab"
              aria-selected={view === v}
              size="sm"
              variant={view === v ? "outline" : "ghost"}
              onClick={() => setView(v)}
            >
              {t(`views.${v}`)}
            </Button>
          ))}
        </div>
        {!adding && (
          <Button onClick={() => setAdding(true)} data-testid="add-video">
            <Plus /> {t("new")}
          </Button>
        )}
      </div>
      {adding && <NewProject onDone={() => setAdding(false)} />}
      {projects.isPending ? (
        <LoadingState />
      ) : projects.error ? (
        <ErrorState error={projects.error} onRetry={() => void projects.refetch()} />
      ) : view === "week" ? (
        <Week projects={projects.data} />
      ) : projects.data.length ? (
        <ul className={cn("grid gap-2 lg:grid-cols-2")}>
          {projects.data.map((p) => (
            <ProjectCard key={p.id} project={p} />
          ))}
        </ul>
      ) : (
        <EmptyState title={t(archived ? "emptyArchived" : "empty")} hint={archived ? undefined : t("emptyHint")} />
      )}
    </div>
  );
}
