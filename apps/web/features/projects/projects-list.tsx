"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ChevronRight, Folder, Plus, Sparkles } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { createProject, listProjects, projectKeys } from "@/lib/api/projects";

import { useRefreshProjects } from "./use-refresh";

/**
 * «Проекты», like ChatGPT's and Claude's: the owner's projects — most of them gathered by moloko
 * itself; each opens its own page with its chats and tasks.
 */
export function ProjectsList() {
  const t = useTranslations("projects");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal) });
  return (
    <div className="flex flex-col gap-3" data-testid="projects-page">
      <NewProject />
      {projects.isPending && <SkeletonRows rows={4} />}
      {projects.error && (
        <div role="alert" className="flex flex-col items-start gap-2 text-sm">
          <p>{toMessage(projects.error).message}</p>
          <Button variant="outline" size="sm" onClick={() => projects.refetch()}>
            {tc("retry")}
          </Button>
        </div>
      )}
      {projects.data?.length === 0 && <p className="py-4 text-sm text-muted-foreground">{t("empty")}</p>}
      {projects.data && projects.data.length > 0 && (
        <ul className="divide-y divide-(--glass-line) overflow-hidden rounded-2xl bg-surface card-frame" data-testid="projects-list">
          {projects.data.map((p) => (
            <li key={p.id}>
              <Link href={`/projects/${p.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-accent pointer-coarse:min-h-14" data-testid="project-row">
                <Folder className="size-4 shrink-0 text-muted-foreground" />
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-medium">{p.name}</span>
                  <span className="truncate text-xs text-muted-foreground">
                    {t("count", { chats: p.chats ?? 0, tasks: p.tasks ?? 0 })}
                    {p.description && ` · ${p.description}`}
                  </span>
                </span>
                {p.created_by === "moloko" && (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-accent px-1.5 py-0.5 text-xs text-muted-foreground">
                    <Sparkles className="size-3" /> {t("byMoloko")}
                  </span>
                )}
                <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function NewProject() {
  const t = useTranslations("projects");
  const toMessage = useErrorMessage();
  const refresh = useRefreshProjects();
  const router = useRouter();
  const [name, setName] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: (value: string) => createProject({ name: value }),
    onSuccess: (p) => {
      refresh();
      router.push(`/projects/${p.id}`);
    },
  });
  if (name === null) {
    return (
      <Button variant="outline" size="sm" className="self-start" onClick={() => setName("")} data-testid="project-new">
        <Plus /> {t("new")}
      </Button>
    );
  }
  return (
    <form
      className="flex flex-col gap-1"
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim()) create.mutate(name.trim());
      }}
    >
      <div className="flex gap-2">
        <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder={t("namePlaceholder")} maxLength={100} aria-label={t("new")} />
        <Button type="submit" disabled={!name.trim() || create.isPending}>
          {t("create")}
        </Button>
        <Button type="button" variant="ghost" onClick={() => setName(null)}>
          {t("cancel")}
        </Button>
      </div>
      {create.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(create.error).message}
        </p>
      )}
    </form>
  );
}
