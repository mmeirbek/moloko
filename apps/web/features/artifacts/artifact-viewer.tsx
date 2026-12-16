"use client";

import type { ArtifactOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";

import { Archive, ArchiveRestore, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { MarkdownBody } from "@/features/chat/markdown";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { archiveArtifact, artifactKeys, getArtifact, getArtifactVersion, restoreArtifact } from "@/lib/api/artifacts";
import { useDocumentTitle } from "@/lib/hooks";

import { artifactFrameProps } from "./frame";

function Markdown({ id, version }: { id: string; version: number }) {
  const content = useQuery({
    queryKey: artifactKeys.version(id, version),
    queryFn: ({ signal }) => getArtifactVersion(id, version, signal),
    staleTime: Infinity, // a version never changes
  });
  if (content.isPending) return <LoadingState className="p-4" />;
  if (content.error) return <ErrorState error={content.error} onRetry={() => void content.refetch()} className="p-4" />;
  return (
    <div className="mx-auto w-full max-w-3xl overflow-x-hidden px-4 py-6 text-sm leading-relaxed">
      <MarkdownBody text={content.data.content} />
    </div>
  );
}

function Body({ artifact, version }: { artifact: ArtifactOut; version: number }) {
  if (artifact.kind === "markdown") return <Markdown id={artifact.id} version={version} />;
  return <iframe key={version} {...artifactFrameProps(artifact.id, version, artifact.title)} className="size-full border-0 bg-white" data-testid="artifact-frame" />;
}

/**
 * The full-screen viewer (also on a phone): close, title, versions, archive / restore, and the
 * page itself — html and svg in a sandboxed frame, markdown with the app's safe renderer.
 */
export function ArtifactViewer({ id, initialVersion }: { id: string; initialVersion?: number }) {
  const t = useTranslations("artifacts");
  const format = useFormatter();
  const router = useRouter();
  const uid = useId();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const artifact = useQuery({ queryKey: artifactKeys.detail(id), queryFn: ({ signal }) => getArtifact(id, signal) });
  const [picked, setPicked] = useState<number | null>(initialVersion ?? null);
  useDocumentTitle(artifact.data?.title ?? null);
  const archived = !!artifact.data?.archived_at;
  const toggle = useMutation({
    mutationFn: () => (archived ? restoreArtifact(id) : archiveArtifact(id)),
    onSuccess: (out) => {
      queryClient.setQueryData(artifactKeys.detail(id), out);
      void queryClient.invalidateQueries({ queryKey: artifactKeys.all });
    },
  });
  const close = () => {
    if (window.history.length > 1) router.back();
    else router.push("/artifacts");
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const data = artifact.data;
  const versions = data?.versions ?? [];
  const known = versions.some((v) => v.version === picked);
  const version = data ? (picked && known ? picked : data.version) : 0;
  return (
    <div className="fixed inset-0 z-40 flex flex-col bg-background pt-[env(safe-area-inset-top)]" data-testid="artifact-viewer" role="dialog" aria-modal="true" aria-labelledby={`${uid}-title`}>
      <header className="flex min-h-12 flex-wrap items-center gap-2 border-b px-2 py-1.5">
        <Button variant="ghost" size="icon" onClick={close} aria-label={t("close")} title={t("close")} data-testid="artifact-close">
          <X />
        </Button>
        <h1 id={`${uid}-title`} className="min-w-0 flex-1 truncate text-sm font-semibold">
          {data?.title ?? ""}
          {archived && <span className="ml-2 font-normal text-muted-foreground">{t("archivedMark")}</span>}
        </h1>
        {versions.length > 1 && (
          <select
            aria-label={t("versions")}
            value={version}
            onChange={(e) => setPicked(Number(e.target.value))}
            className="max-w-[45vw] truncate bg-background px-2 py-1 text-base md:text-sm pixel-frame"
            data-testid="artifact-version"
          >
            {[...versions].reverse().map((v) => (
              <option key={v.version} value={v.version}>
                {t("version", { n: v.version })} · {format.dateTime(new Date(v.created_at), { dateStyle: "short", timeStyle: "short" })}
                {v.note ? ` · ${v.note}` : ""}
              </option>
            ))}
          </select>
        )}
        {data && (
          <Button variant="ghost" size="sm" onClick={() => toggle.mutate()} disabled={toggle.isPending} data-testid="artifact-archive">
            {archived ? <ArchiveRestore /> : <Archive />}
            <span className="max-sm:sr-only">{archived ? t("restore") : t("archive")}</span>
          </Button>
        )}
      </header>
      {toggle.error && (
        <p role="alert" className="px-3 py-2 text-sm text-destructive">
          {toMessage(toggle.error).message}
        </p>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {artifact.isPending ? (
          <LoadingState className="p-4" />
        ) : artifact.error ? (
          <ErrorState error={artifact.error} onRetry={() => void artifact.refetch()} className="p-4" />
        ) : (
          <Body artifact={artifact.data} version={version} />
        )}
      </div>
    </div>
  );
}
