"use client";

import type { EpisodeOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Check, Pencil, RotateCcw, Sparkles, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { EmptyState } from "@/features/mascot/empty-state";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { deleteEpisode, episodeKeys, listEpisodes, updateEpisode } from "@/lib/api/episodes";
import { cn } from "@/lib/utils";

import { draftOf, episodePatch, localDay, type EpisodeDraft } from "./episodes";

const textareaClass = "bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken";

function EpisodeEditor({ episode, onDone }: { episode: EpisodeOut; onDone: () => void }) {
  const t = useTranslations("episodes");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [draft, setDraft] = useState<EpisodeDraft>(() => draftOf(episode));
  const set = (key: keyof EpisodeDraft) => (e: { target: { value: string } }) =>
    setDraft((d) => ({ ...d, [key]: e.target.value }));
  const endsBeforeStart = Boolean(draft.happened_until && draft.happened_until < draft.happened_at);
  const valid = Boolean(draft.title.trim() && draft.what.trim() && draft.happened_at) && !endsBeforeStart;
  const save = useMutation({
    mutationFn: () => updateEpisode(episode.id, episodePatch(episode, draft)),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: episodeKeys.all });
      onDone();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    if (valid) save.mutate();
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 bg-surface p-4 pixel-frame">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("title")}</Label>
        <Input id={`${uid}-title`} value={draft.title} maxLength={200} onChange={set("title")} autoFocus />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-what`}>{t("what")}</Label>
        <textarea id={`${uid}-what`} rows={3} value={draft.what} onChange={set("what")} className={textareaClass} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-from`}>{t("from")}</Label>
          <Input id={`${uid}-from`} type="date" value={draft.happened_at} onChange={set("happened_at")} required />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-until`}>{t("until")}</Label>
          <Input
            id={`${uid}-until`}
            type="date"
            value={draft.happened_until}
            min={draft.happened_at}
            onChange={set("happened_until")}
            aria-invalid={endsBeforeStart}
          />
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-feeling`}>{t("feeling")}</Label>
        <Input id={`${uid}-feeling`} value={draft.feeling} maxLength={200} onChange={set("feeling")} />
        <p className="text-xs text-muted-foreground">{t("feelingHint")}</p>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-outcome`}>{t("outcome")}</Label>
        <textarea
          id={`${uid}-outcome`}
          rows={2}
          value={draft.outcome}
          onChange={set("outcome")}
          className={textareaClass}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-status`}>{t("status")}</Label>
        <select
          id={`${uid}-status`}
          value={draft.status}
          onChange={(e) => setDraft((d) => ({ ...d, status: e.target.value as EpisodeDraft["status"] }))}
          className="h-10 bg-background px-2 text-sm pixel-frame pixel-sunken"
        >
          <option value="open">{t("open")}</option>
          <option value="closed">{t("closed")}</option>
        </select>
      </div>
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={!valid || save.isPending}>
          {t("save")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

function EpisodeItem({ episode }: { episode: EpisodeOut }) {
  const t = useTranslations("episodes");
  const confirm = useConfirm();
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: episodeKeys.all });
  const closed = episode.status === "closed";
  const toggle = useMutation({
    mutationFn: () => updateEpisode(episode.id, { status: closed ? "open" : "closed" }),
    onSuccess: invalidate,
  });
  const remove = useMutation({ mutationFn: () => deleteEpisode(episode.id), onSuccess: invalidate });
  const error = toggle.error ?? remove.error;
  const day = (iso: string) => format.dateTime(localDay(iso), { dateStyle: "medium" });
  const dates =
    episode.happened_until && episode.happened_until !== episode.happened_at
      ? t("span", { from: day(episode.happened_at), until: day(episode.happened_until) })
      : day(episode.happened_at);

  if (editing) return <EpisodeEditor episode={episode} onDone={() => setEditing(false)} />;
  return (
    <li className={cn("flex flex-col gap-2 bg-surface p-4 pixel-frame", closed && "opacity-80")} data-episode-id={episode.id}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <p className="font-medium break-words">{episode.title}</p>
          <p className="text-xs text-muted-foreground">
            {dates} · {closed ? t("closed") : t("open")}
          </p>
          {episode.created_by === "learned" && (
            <p className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
              <Sparkles className="size-3.5" aria-hidden /> {t("learned")}
            </p>
          )}
        </div>
        <div className="flex gap-1">
          <Button
            size="icon"
            variant="ghost"
            aria-label={closed ? t("reopen") : t("close")}
            title={closed ? t("reopen") : t("close")}
            disabled={toggle.isPending}
            onClick={() => toggle.mutate()}
          >
            {closed ? <RotateCcw /> : <Check />}
          </Button>
          <Button size="icon" variant="ghost" aria-label={t("edit")} onClick={() => setEditing(true)}>
            <Pencil />
          </Button>
          <Button
            size="icon"
            variant="ghost"
            aria-label={t("forget")}
            disabled={remove.isPending}
            onClick={async () => {
              if (await confirm({ title: t("forgetConfirm", { title: episode.title }), confirmLabel: t("forget"), destructive: true }))
                remove.mutate();
            }}
          >
            <Trash2 />
          </Button>
        </div>
      </div>
      <p className="text-sm whitespace-pre-wrap break-words">{episode.what}</p>
      {(episode.feeling || episode.outcome) && (
        <dl className="flex flex-col gap-1 text-sm">
          {episode.feeling && (
            <div>
              <dt className="inline text-muted-foreground">{t("feeling")}: </dt>
              <dd className="inline break-words">«{episode.feeling}»</dd>
            </div>
          )}
          {episode.outcome && (
            <div>
              <dt className="inline text-muted-foreground">{t("outcome")}: </dt>
              <dd className="inline break-words">{episode.outcome}</dd>
            </div>
          )}
        </dl>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </li>
  );
}

/** Settings → Memory → Events: what happened in the owner's life, open ones first. */
export function EpisodesPanel() {
  const t = useTranslations("episodes");
  const episodes = useQuery({ queryKey: episodeKeys.all, queryFn: ({ signal }) => listEpisodes(signal) });
  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-prose text-sm text-muted-foreground">{t("intro")}</p>
      {episodes.isPending && <LoadingState />}
      {episodes.isError && !episodes.data && <ErrorState error={episodes.error} onRetry={() => episodes.refetch()} />}
      <ul className="flex flex-col gap-3">
        {episodes.data?.map((e) => (
          <EpisodeItem key={e.id} episode={e} />
        ))}
      </ul>
      {episodes.data?.length === 0 && <EmptyState title={t("empty")} mood="sleep" className="rounded-2xl border border-dashed" />}
    </div>
  );
}
