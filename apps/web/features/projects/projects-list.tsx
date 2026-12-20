"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Folder, Plus, Sparkles } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { ListRow } from "@/components/ui/list-row";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState } from "@/features/system/query-state";
import { createProject, listProjects, projectKeys } from "@/lib/api/projects";

import { useRefreshProjects } from "./use-refresh";

/**
 * «Проекты», like ChatGPT's and Claude's: the owner's projects — most of them gathered by moloko
 * itself; each opens its own page with its chats and tasks.
 */
export function ProjectsList() {
  const t = useTranslations("projects");
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal) });
  return (
    <div className="flex flex-col gap-3" data-testid="projects-page">
      {projects.data?.length !== 0 && <NewProject />}
      {projects.isPending && <SkeletonRows rows={4} />}
      {projects.error && (
        <ErrorState error={projects.error} onRetry={() => void projects.refetch()} />
      )}
      {projects.data?.length === 0 && <EmptyState title={t("empty")} hint={t("emptyHint")} action={<NewProject />} />}
      {projects.data && projects.data.length > 0 && (
        <ul className="surface-list" data-testid="projects-list">
          {projects.data.map((p) => (
            <ListRow
              key={p.id}
              href={`/projects/${p.id}`}
              icon={<Folder className="size-4 shrink-0 text-muted-foreground" />}
              title={p.name}
              hint={
                <span className="block truncate text-xs">
                  {t("count", { chats: p.chats ?? 0, tasks: p.tasks ?? 0 })}
                  {p.description && ` · ${p.description}`}
                </span>
              }
              trailing={
                p.created_by === "moloko" && (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-accent px-1.5 py-0.5 text-xs text-muted-foreground">
                    <Sparkles className="size-3" /> {t("byMoloko")}
                  </span>
                )
              }
              testId="project-row"
            />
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
