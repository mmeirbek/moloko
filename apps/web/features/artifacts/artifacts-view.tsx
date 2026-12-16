"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/features/mascot/empty-state";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { artifactKeys, listArtifacts } from "@/lib/api/artifacts";

import { ArtifactCard } from "./artifact-card";

/** /artifacts: every page agents and the chat made, newest change first; archived apart. */
export function ArtifactsView() {
  const t = useTranslations("artifacts");
  const [archived, setArchived] = useState(false);
  const filter = { archived };
  const list = useQuery({ queryKey: artifactKeys.list(filter), queryFn: ({ signal }) => listArtifacts(filter, signal) });
  return (
    <div className="flex flex-col gap-4">
      <div className="flex gap-1" role="tablist" aria-label={t("viewLabel")}>
        {([false, true] as const).map((v) => (
          <Button key={String(v)} role="tab" aria-selected={archived === v} size="sm" variant={archived === v ? "outline" : "ghost"} onClick={() => setArchived(v)}>
            {t(v ? "views.archived" : "views.active")}
          </Button>
        ))}
      </div>
      {list.isPending ? (
        <LoadingState />
      ) : list.error ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.data.length ? (
        <ul className="grid gap-2 lg:grid-cols-2" data-testid="artifacts-list">
          {list.data.map((a) => (
            <li key={a.id} className="min-w-0">
              <ArtifactCard artifact={a} />
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState title={t(archived ? "emptyArchived" : "empty")} hint={archived ? undefined : t("emptyHint")} />
      )}
    </div>
  );
}
