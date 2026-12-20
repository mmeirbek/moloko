"use client";

import type { WorkProjectOut } from "@moloko/shared-types";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import { ArrowLeft, Folder, ListChecks, MessageSquare, Pencil, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { useChatTitle } from "@/features/chat/chat-title";
import {
  chatPage,
  deleteProject,
  feedKeys,
  listProjects,
  mergeProject,
  projectKeys,
  taskPage,
  updateProject,
} from "@/lib/api/projects";
import { taskHref } from "@/lib/routes";

import { useRefreshProjects } from "./use-refresh";

/** One project on its own page: its chats and its tasks; rename, merge, delete. */
export function ProjectPage({ id }: { id: string }) {
  const t = useTranslations("projects");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal) });
  const project = projects.data?.find((p) => p.id === id);
  return (
    <div className="flex flex-col gap-4" data-testid="project-view">
      <Link href="/projects" className="inline-flex min-h-11 items-center gap-1 self-start text-sm font-medium text-sky hover:opacity-80" data-testid="projects-back">
        <ArrowLeft className="size-4" /> {t("back")}
      </Link>
      {projects.isPending && <SkeletonRows rows={3} />}
      {projects.error && (
        <div role="alert" className="flex flex-col items-start gap-2 text-sm">
          <p>{toMessage(projects.error).message}</p>
          <Button variant="outline" size="sm" onClick={() => projects.refetch()}>
            {tc("retry")}
          </Button>
        </div>
      )}
      {projects.data && !project && <p className="text-sm text-muted-foreground">{t("notFound")}</p>}
      {project && <ProjectView project={project} others={projects.data!.filter((p) => p.id !== id)} />}
    </div>
  );
}

function ProjectView({ project, others }: { project: WorkProjectOut; others: WorkProjectOut[] }) {
  const t = useTranslations("projects");
  const toMessage = useErrorMessage();
  const confirm = useConfirm();
  const refresh = useRefreshProjects();
  const router = useRouter();
  const chatTitle = useChatTitle();
  const [name, setName] = useState<string | null>(null);
  const [merging, setMerging] = useState(false);
  const chats = useQuery({
    queryKey: feedKeys.projectChats(project.id),
    queryFn: ({ signal }) => chatPage({ projectId: project.id, limit: 100 }, signal),
  });
  const tasks = useQuery({
    queryKey: feedKeys.projectTasks(project.id),
    queryFn: ({ signal }) => taskPage({ projectId: project.id, limit: 100 }, signal),
  });
  const rename = useMutation({
    mutationFn: (value: string) => updateProject(project.id, { name: value }),
    onSuccess: () => {
      refresh();
      setName(null);
    },
  });
  const merge = useMutation({
    mutationFn: (into: string) => mergeProject(project.id, into),
    onSuccess: (into) => {
      refresh();
      router.push(`/projects/${into.id}`);
    },
  });
  const remove = useMutation({
    mutationFn: () => deleteProject(project.id),
    onSuccess: () => {
      refresh();
      router.push("/projects");
    },
  });
  const error = rename.error ?? merge.error ?? remove.error ?? chats.error ?? tasks.error;
  const chatItems = (chats.data?.items ?? []).map((c) => ({ key: c.id, href: `/chat/${c.id}`, title: chatTitle(c.title) }));
  // A task handed off from a chat is shown in that chat; its parts, in their task.
  const taskItems = (tasks.data?.items ?? [])
    .filter((x) => !x.parent_task_id && typeof x.extra?.conversation_id !== "string")
    .map((x) => ({ key: x.id, href: taskHref(x.id), title: x.title }));
  const loading = chats.isPending || tasks.isPending;

  return (
    <>
      {name === null ? (
        <div className="flex items-start gap-2">
          <Folder className="mt-1.5 size-6 shrink-0 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight break-words md:text-3xl">{project.name}</h1>
            {project.description && <p className="text-sm text-muted-foreground">{project.description}</p>}
          </div>
        </div>
      ) : (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) rename.mutate(name.trim());
          }}
        >
          <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} maxLength={100} aria-label={t("rename")} />
          <Button type="submit" disabled={!name.trim() || rename.isPending}>
            {t("save")}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setName(null)}>
            {t("cancel")}
          </Button>
        </form>
      )}
      <div className="flex flex-wrap gap-1.5">
        <Button variant="outline" size="sm" onClick={() => setName(project.name)} data-testid="project-rename">
          <Pencil /> {t("rename")}
        </Button>
        {others.length > 0 && (
          <Button variant="outline" size="sm" onClick={() => setMerging(!merging)} aria-expanded={merging} data-testid="project-merge">
            <Folder /> {t("merge")}
          </Button>
        )}
        <Button
          variant="ghost"
          size="sm"
          className="text-destructive"
          disabled={remove.isPending}
          onClick={async () => {
            if (await confirm({ title: t("deleteConfirm", { name: project.name }), confirmLabel: t("delete"), destructive: true })) remove.mutate();
          }}
          data-testid="project-delete"
        >
          <Trash2 /> {t("delete")}
        </Button>
      </div>
      {merging && (
        <div className="flex flex-col gap-1 rounded-xl border p-2">
          <p className="px-2 text-xs text-muted-foreground">{t("mergeInto")}</p>
          {others.map((o) => (
            <button
              key={o.id}
              type="button"
              disabled={merge.isPending}
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-accent pointer-coarse:min-h-11"
              onClick={async () => {
                if (await confirm({ title: t("mergeConfirm", { from: project.name, into: o.name }), confirmLabel: t("merge") })) merge.mutate(o.id);
              }}
            >
              <Folder className="size-4 text-muted-foreground" /> {o.name}
            </button>
          ))}
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
      {loading && <SkeletonRows rows={3} />}
      {!loading && chatItems.length === 0 && taskItems.length === 0 && <p className="text-sm text-muted-foreground">{t("itemsEmpty")}</p>}
      {chatItems.length > 0 && (
        <Items title={t("chats")} testId="project-chats">
          {chatItems.map((item) => (
            <Item key={item.key} href={item.href} icon={<MessageSquare className="size-4 shrink-0 text-muted-foreground" />} title={item.title} />
          ))}
        </Items>
      )}
      {taskItems.length > 0 && (
        <Items title={t("tasks")} testId="project-tasks">
          {taskItems.map((item) => (
            <Item key={item.key} href={item.href} icon={<ListChecks className="size-4 shrink-0 text-muted-foreground" />} title={item.title} />
          ))}
        </Items>
      )}
    </>
  );
}

function Items({ title, testId, children }: { title: string; testId: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5" aria-label={title} data-testid={testId}>
      <h2 className="text-sm font-medium text-muted-foreground">{title}</h2>
      <ul className="divide-y divide-(--glass-line) overflow-hidden rounded-2xl bg-surface card-frame">{children}</ul>
    </section>
  );
}

function Item({ href, icon, title }: { href: string; icon: ReactNode; title: string }) {
  return (
    <li>
      <Link href={href} className="flex items-center gap-2.5 px-4 py-2.5 text-sm hover:bg-accent pointer-coarse:min-h-12">
        {icon}
        <span className="truncate">{title}</span>
      </Link>
    </li>
  );
}
