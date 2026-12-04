"use client";

import type { ConversationOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Folder, Star } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { MoveDialog } from "@/features/projects/move-dialog";
import { usePlacement } from "@/features/projects/use-placement";
import { listProjects, projectKeys } from "@/lib/api/projects";
import { cn } from "@/lib/utils";

/** The chat's project and its star, at the top right of the chat (#128). */
export function ChatActions({ chat, title }: { chat: ConversationOut; title: string }) {
  const t = useTranslations("projects");
  const place = usePlacement();
  const [moving, setMoving] = useState(false);
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal) });
  const project = projects.data?.find((p) => p.id === chat.project_id);
  const item = { kind: "chat" as const, id: chat.id };
  const starred = Boolean(chat.starred_at);
  return (
    <div className="mx-auto flex w-full max-w-3xl items-center justify-end gap-1 px-1" data-testid="chat-actions">
      <Button
        variant="ghost"
        size="sm"
        onClick={() => setMoving(true)}
        title={project ? t("chip", { name: project.name }) : t("noChip")}
        className="max-w-[60%] text-muted-foreground"
        data-testid="chat-project"
      >
        <Folder />
        <span className="truncate">{project ? project.name : t("noChip")}</span>
      </Button>
      <Button
        variant="ghost"
        size="icon"
        aria-pressed={starred}
        aria-label={starred ? t("unstar") : t("star")}
        title={starred ? t("unstar") : t("star")}
        disabled={place.isPending}
        onClick={() => place.mutate({ item, change: { starred: !starred } })}
        data-testid="chat-star"
      >
        <Star className={cn(starred && "fill-amber-400 text-amber-500")} />
      </Button>
      {moving && <MoveDialog item={item} title={title} projectId={chat.project_id} onClose={() => setMoving(false)} />}
    </div>
  );
}
