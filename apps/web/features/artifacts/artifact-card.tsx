"use client";

import type { ArtifactOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";

import { AppWindow } from "@/components/icons";
import { artifactKeys, listArtifacts, type ArtifactFilter } from "@/lib/api/artifacts";

/** A page an agent or the chat made: title, kind, version; opens the full-screen viewer. */
export function ArtifactCard({ artifact, version }: { artifact: ArtifactOut; version?: number }) {
  const t = useTranslations("artifacts");
  const format = useFormatter();
  const shown = version ?? artifact.version;
  return (
    <Link
      href={`/artifacts/${artifact.id}?v=${shown}`}
      className="flex min-w-0 items-center gap-3 rounded-2xl bg-surface p-3 pixel-frame hover:bg-accent"
      data-testid="artifact-card"
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted">
        <AppWindow className="size-4 text-muted-foreground" aria-hidden />
      </span>
      <span className="flex min-w-0 flex-col">
        <span className="truncate text-sm font-medium">{artifact.title}</span>
        <span className="truncate text-xs text-muted-foreground">
          {t(`kinds.${artifact.kind}`)} · {t("version", { n: shown })}
          {shown !== artifact.version && ` · ${t("newer", { n: artifact.version })}`}
          {artifact.archived_at && ` · ${t("archivedMark")}`}
          {" · "}
          {format.dateTime(new Date(artifact.updated_at), { dateStyle: "short", timeStyle: "short" })}
        </span>
      </span>
      <span className="ml-auto shrink-0 text-xs font-medium text-primary">{t("open")}</span>
    </Link>
  );
}

/**
 * The artifacts made in one chat answer (`messageId`: the version made there) or in a task and
 * its parts (the newest version). One query per chat or task, shared by its messages.
 */
export function MadeHere({ filter, messageId }: { filter: ArtifactFilter; messageId?: string }) {
  const list = useQuery({ queryKey: artifactKeys.list(filter), queryFn: ({ signal }) => listArtifacts(filter, signal) });
  const made = (list.data ?? []).flatMap((a) => {
    if (!messageId) return [{ artifact: a, version: a.version }]; // a task and its parts
    const last = (a.versions ?? []).filter((v) => v.message_id === messageId).at(-1);
    return last ? [{ artifact: a, version: last.version }] : [];
  });
  if (!made.length) return null;
  return (
    <ul className="flex flex-col gap-2" data-testid="artifacts-made-here">
      {made.map(({ artifact, version }) => (
        <li key={artifact.id}>
          <ArtifactCard artifact={artifact} version={version} />
        </li>
      ))}
    </ul>
  );
}
