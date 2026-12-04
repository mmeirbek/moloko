"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Folder, Star } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { MoveDialog } from "@/features/projects/move-dialog";
import { usePlacement, type ItemRef } from "@/features/projects/use-placement";
import { listProjects, projectKeys } from "@/lib/api/projects";
import { cn } from "@/lib/utils";

function useProject(projectId: string | null | undefined) {
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal) });
  return projects.data?.find((p) => p.id === projectId);
}

/**
 * The chat's (or the task's) project and its star, in the chat's header next to the panel's
 * button (#128): the project opens «Переместить в проект», the star adds it to «Избранное».
 */
export function ChatActions({
  item,
  title,
  starredAt,
  projectId,
}: {
  item: ItemRef;
  title: string;
  starredAt: string | null | undefined;
  projectId: string | null | undefined;
}) {
  const t = useTranslations("projects");
  const place = usePlacement();
  const [moving, setMoving] = useState(false);
  const project = useProject(projectId);
  const starred = Boolean(starredAt);
  const label = project ? t("chip", { name: project.name }) : t("noChip");
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={() => setMoving(true)}
        title={label}
        aria-label={label}
        className="min-w-0 max-w-40 text-muted-foreground"
        data-testid="chat-project"
      >
        <Folder />
        {/* Without a project only the folder shows on phones (the header is narrow). */}
        <span className={cn("truncate", !project && "max-sm:sr-only")}>{project ? project.name : t("noChip")}</span>
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        aria-pressed={starred}
        aria-label={starred ? t("unstar") : t("star")}
        title={starred ? t("unstar") : t("star")}
        disabled={place.isPending}
        onClick={() => place.mutate({ item, change: { starred: !starred } })}
        className="text-muted-foreground"
        data-testid="chat-star"
      >
        <Star className={cn(starred && "fill-amber-400 text-amber-500")} />
      </Button>
      {moving && <MoveDialog item={item} title={title} projectId={projectId} onClose={() => setMoving(false)} />}
    </>
  );
}

/** The project's name for the chat's right panel (#128); nothing when the chat has none. */
export function ChatProject({ projectId }: { projectId: string | null | undefined }) {
  const project = useProject(projectId);
  if (!project) return null;
  return (
    <p className="flex items-center gap-1.5 text-xs" data-testid="chat-panel-project">
      <Folder className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />
      <span className="truncate">{project.name}</span>
    </p>
  );
}
