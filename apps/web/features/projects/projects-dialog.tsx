"use client";

import type { WorkProjectOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { ArrowLeft, ChevronRight, Folder, ListChecks, MessageSquare, Pencil, Plus, Sparkles, Trash2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { SkeletonRows } from "@/components/ui/skeleton";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { useChatTitle } from "@/features/chat/chat-title";
import { chatKeys } from "@/lib/api/chat";
import { taskKeys } from "@/lib/api/agents";
import {
  chatPage,
  createProject,
  deleteProject,
  feedKeys,
  listProjects,
  mergeProject,
  projectKeys,
  taskPage,
  updateProject,
} from "@/lib/api/projects";
import { taskHref } from "@/lib/routes";

const chatPath = (id: string) => `/chat/${id}`;

/**
 * «Проекты», like ChatGPT's and Claude's: the owner's projects — most of them gathered by
 * moloko itself — and, inside one, its chats and tasks. Rename, merge, delete, create.
 */
export function ProjectsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useTranslations("projects");
  const tc = useTranslations("common");
  const [openId, setOpenId] = useState<string | null>(null);
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal), enabled: open });
  const chosen = projects.data?.find((p) => p.id === openId);
  const close = () => {
    setOpenId(null);
    onClose();
  };

  return (
    <Dialog open={open} onClose={close} labelledBy="projects-title" data-testid="projects-dialog" className="sm:w-[min(36rem,calc(100vw-2rem))]">
      <div className="flex max-h-[85dvh] flex-col gap-3 p-4 sm:max-h-[min(40rem,calc(100dvh-4rem))]">
        <div className="flex items-center justify-between gap-2">
          {chosen ? (
            <Button variant="ghost" size="sm" onClick={() => setOpenId(null)} className="-ml-2" data-testid="projects-back">
              <ArrowLeft /> {t("back")}
            </Button>
          ) : (
            <h2 id="projects-title" className="font-semibold text-lg">
              {t("title")}
            </h2>
          )}
          <Button variant="ghost" size="icon" onClick={close} aria-label={tc("close")}>
            <X />
          </Button>
        </div>
        {chosen ? (
          <ProjectView project={chosen} others={(projects.data ?? []).filter((p) => p.id !== chosen.id)} onGone={() => setOpenId(null)} onNavigate={close} />
        ) : (
          <>
            <p className="text-sm text-muted-foreground">{t("hint")}</p>
            <NewProject onCreated={setOpenId} />
            {projects.isPending && <SkeletonRows rows={4} />}
            {projects.data?.length === 0 && <p className="py-4 text-center text-sm text-muted-foreground">{t("empty")}</p>}
            <ul className="-mx-1 flex min-h-0 flex-col gap-0.5 overflow-y-auto" data-testid="projects-list">
              {projects.data?.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    onClick={() => setOpenId(p.id)}
                    className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-accent pointer-coarse:min-h-12"
                    data-testid="project-row"
                  >
                    <Folder className="size-4 shrink-0 text-muted-foreground" />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="truncate text-sm font-medium">{p.name}</span>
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
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </Dialog>
  );
}

function useRefresh() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: projectKeys.all });
    void queryClient.invalidateQueries({ queryKey: chatKeys.list });
    void queryClient.invalidateQueries({ queryKey: taskKeys.all });
  };
}

function NewProject({ onCreated }: { onCreated: (id: string) => void }) {
  const t = useTranslations("projects");
  const toMessage = useErrorMessage();
  const refresh = useRefresh();
  const [name, setName] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: (value: string) => createProject({ name: value }),
    onSuccess: (p) => {
      refresh();
      setName(null);
      onCreated(p.id);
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

function ProjectView({
  project,
  others,
  onGone,
  onNavigate,
}: {
  project: WorkProjectOut;
  others: WorkProjectOut[];
  onGone: () => void;
  onNavigate: () => void;
}) {
  const t = useTranslations("projects");
  const toMessage = useErrorMessage();
  const confirm = useConfirm();
  const refresh = useRefresh();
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
    onSuccess: () => {
      refresh();
      onGone();
    },
  });
  const remove = useMutation({
    mutationFn: () => deleteProject(project.id),
    onSuccess: () => {
      refresh();
      onGone();
    },
  });
  const error = rename.error ?? merge.error ?? remove.error;
  const items = [
    ...(chats.data?.items ?? []).map((c) => ({ key: `c:${c.id}`, href: chatPath(c.id), title: chatTitle(c.title), task: false })),
    ...(tasks.data?.items ?? [])
      .filter((x) => !x.parent_task_id && typeof x.extra?.conversation_id !== "string")
      .map((x) => ({ key: `t:${x.id}`, href: taskHref(x.id), title: x.title, task: true })),
  ];

  return (
    <div className="flex min-h-0 flex-col gap-3" data-testid="project-view">
      {name === null ? (
        <div className="flex items-start gap-2">
          <Folder className="mt-1 size-5 shrink-0 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <h2 id="projects-title" className="font-semibold text-lg break-words">
              {project.name}
            </h2>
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
      {(chats.isPending || tasks.isPending) && <SkeletonRows rows={3} />}
      {!chats.isPending && !tasks.isPending && items.length === 0 && <p className="text-sm text-muted-foreground">{t("itemsEmpty")}</p>}
      <ul className="-mx-1 flex min-h-0 flex-col gap-0.5 overflow-y-auto border-t pt-2">
        {items.map((item) => (
          <li key={item.key}>
            <Link href={item.href} onClick={onNavigate} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm hover:bg-accent pointer-coarse:min-h-11">
              {item.task ? <ListChecks className="size-4 shrink-0 text-muted-foreground" /> : <MessageSquare className="size-4 shrink-0 text-muted-foreground" />}
              <span className="truncate">{item.title}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
