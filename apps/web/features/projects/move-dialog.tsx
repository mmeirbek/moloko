"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { Check, Folder, Plus, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { createProject, listProjects, projectKeys } from "@/lib/api/projects";
import { cn } from "@/lib/utils";

import { usePlacement, type ItemRef } from "./use-placement";

/** «Переместить в проект»: the projects, «Без проекта», or a new one made on the spot. */
export function MoveDialog({
  item,
  title,
  projectId,
  onClose,
}: {
  item: ItemRef;
  title: string;
  projectId: string | null | undefined;
  onClose: () => void;
}) {
  const t = useTranslations("projects");
  const tc = useTranslations("common");
  const toMessage = useErrorMessage();
  const heading = useId();
  const projects = useQuery({ queryKey: projectKeys.all, queryFn: ({ signal }) => listProjects(signal) });
  const place = usePlacement();
  const [name, setName] = useState("");
  const create = useMutation({ mutationFn: () => createProject({ name: name.trim() }) });
  const error = place.error ?? create.error;

  async function moveTo(id: string | null) {
    await place.mutateAsync({ item, change: { project_id: id } });
    onClose();
  }

  const option = (id: string | null, label: string) => {
    const chosen = (projectId ?? null) === id;
    return (
      <li key={id ?? "none"}>
        <button
          type="button"
          onClick={() => void moveTo(id).catch(() => undefined)}
          disabled={place.isPending}
          aria-current={chosen ? "true" : undefined}
          className={cn(
            "flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm hover:bg-accent pointer-coarse:min-h-11",
            chosen && "font-medium",
          )}
        >
          {id ? <Folder className="size-4 shrink-0 text-muted-foreground" /> : <X className="size-4 shrink-0 text-muted-foreground" />}
          <span className="min-w-0 flex-1 truncate">{label}</span>
          {chosen && <Check className="size-4 shrink-0" />}
        </button>
      </li>
    );
  };

  return (
    <Dialog open onClose={onClose} labelledBy={heading} data-testid="move-dialog">
      <div className="flex flex-col gap-3 p-4">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 id={heading} className="font-semibold text-lg">
              {t("moveTitle")}
            </h2>
            <p className="truncate text-sm text-muted-foreground">{title}</p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label={tc("close")}>
            <X />
          </Button>
        </div>
        <ul className="flex max-h-[50dvh] flex-col gap-0.5 overflow-y-auto">
          {(projects.data ?? []).map((p) => option(p.id, p.name))}
          {option(null, t("none"))}
        </ul>
        <form
          className="flex gap-2 border-t pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!name.trim()) return;
            create.mutate(undefined, { onSuccess: (p) => void moveTo(p.id).catch(() => undefined) });
          }}
        >
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("namePlaceholder")} maxLength={100} aria-label={t("new")} />
          <Button type="submit" variant="outline" disabled={!name.trim() || create.isPending}>
            <Plus /> {t("create")}
          </Button>
        </form>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {toMessage(error).message}
          </p>
        )}
      </div>
    </Dialog>
  );
}
