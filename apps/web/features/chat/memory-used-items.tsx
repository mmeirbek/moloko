"use client";

import type { UsedEpisodeOut, UsedFactOut, UsedObservationOut, UsedPreferenceOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { episodeKeys, updateEpisode } from "@/lib/api/episodes";
import { helpKeys, updateHelpPreference } from "@/lib/api/help";
import { markWrong, memoryKeys, undoLearned, updateMemory } from "@/lib/api/memories";
import { decideObservation, sleepKeys } from "@/lib/api/memory-sleep";
import { cn } from "@/lib/utils";

const fieldClass = "min-w-0 flex-1 bg-background px-2 py-1.5 text-base md:text-sm pixel-frame pixel-sunken";

/** A small text button with a finger-sized hit area on phones. */
function Action({ children, onClick, disabled, testId }: { children: ReactNode; onClick: () => void; disabled?: boolean; testId?: string }) {
  return (
    <button
      type="button"
      className="relative hit-area font-medium text-foreground underline-offset-2 hover:underline disabled:opacity-50"
      onClick={onClick}
      disabled={disabled}
      data-testid={testId}
    >
      {children}
    </button>
  );
}

/** One item of the panel: number, text, status line, actions, error. Memory text is shown as text, never as HTML. */
export function ItemShell({
  anchor,
  number,
  dim,
  children,
  testId,
}: {
  anchor?: string;
  number?: number | null;
  dim?: boolean;
  children: ReactNode;
  testId?: string;
}) {
  return (
    <li
      id={anchor}
      tabIndex={anchor ? -1 : undefined}
      className="flex scroll-mt-20 gap-2 px-1 py-1 outline-none focus:bg-muted"
      data-testid={testId}
    >
      {number != null && <span className="min-w-6 shrink-0 font-mono whitespace-nowrap text-muted-foreground">[{number}]</span>}
      <div className={cn("flex min-w-0 flex-1 flex-col gap-1", dim && "text-muted-foreground")}>{children}</div>
    </li>
  );
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return (...keys: (readonly unknown[])[]) => {
    for (const queryKey of [memoryKeys.all, ...keys]) void queryClient.invalidateQueries({ queryKey });
  };
}

function ErrorLine({ error }: { error: unknown }) {
  const toMessage = useErrorMessage();
  if (!error) return null;
  return (
    <p role="alert" className="text-destructive">
      {toMessage(error).message}
    </p>
  );
}

/** A fact: «Неверно» closes it and opens a field for the right text; «Не упоминай» keeps it known but out of prompts. */
export function FactItem({ fact, anchor }: { fact: UsedFactOut; anchor: string }) {
  const t = useTranslations("chat.used");
  const uid = useId();
  const invalidate = useInvalidate();
  const [fixing, setFixing] = useState(false);
  const [text, setText] = useState("");
  const wrong = useMutation({
    mutationFn: (content?: string) => markWrong(fact.id, content),
    onSuccess: (_, content) => {
      invalidate();
      setFixing(!content);
      if (content) setText("");
    },
  });
  const mention = useMutation({ mutationFn: (on: boolean) => updateMemory(fact.id, { mention: on }), onSuccess: () => invalidate() });
  const restore = useMutation({ mutationFn: () => undoLearned(fact.id), onSuccess: () => (setFixing(false), invalidate()) });
  const busy = wrong.isPending || mention.isPending || restore.isPending;
  const current = fact.status === "current";

  function save(e: FormEvent) {
    e.preventDefault();
    if (text.trim()) wrong.mutate(text.trim());
  }

  if (fact.status === "gone") {
    return (
      <ItemShell anchor={anchor} number={fact.n} dim testId="used-fact">
        <p className="italic">{t("gone")}</p>
      </ItemShell>
    );
  }
  return (
    <ItemShell anchor={anchor} number={fact.n} dim={!current} testId="used-fact">
      <p className="break-words whitespace-pre-wrap">
        <span className="font-medium">{fact.title}</span>
        {fact.title && ": "}
        <span className={cn(current ? "text-foreground" : "line-through")}>{fact.content}</span>
      </p>
      {fact.status === "replaced" && <p className="text-foreground">{fact.replacement ? t("replaced", { text: fact.replacement }) : t("closed")}</p>}
      {fact.status === "closed" && !fixing && <p>{t("closed")}</p>}
      {current && !fact.mention && <p>{t("muted")}</p>}
      {fixing && fact.status === "closed" ? (
        <form onSubmit={save} className="flex flex-col gap-1.5" data-testid="used-fact-fix">
          <label htmlFor={`${uid}-fix`}>{t("wrongHint")}</label>
          <div className="flex gap-2">
            <input
              id={`${uid}-fix`}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={t("wrongPlaceholder")}
              className={fieldClass}
              autoFocus
              maxLength={2000}
            />
            <Button type="submit" size="sm" className="h-9" disabled={busy || !text.trim()}>
              {t("save")}
            </Button>
          </div>
          <span className="flex flex-wrap gap-x-3">
            <Action onClick={() => setFixing(false)}>{t("skip")}</Action>
            <Action onClick={() => restore.mutate()} disabled={busy}>
              {t("restore")}
            </Action>
          </span>
        </form>
      ) : (
        <span className="flex flex-wrap gap-x-3 gap-y-1">
          {current && (
            <>
              <Action onClick={() => wrong.mutate(undefined)} disabled={busy} testId="used-fact-wrong">
                {t("wrong")}
              </Action>
              <Action onClick={() => mention.mutate(!fact.mention)} disabled={busy} testId="used-fact-mention">
                {fact.mention ? t("dontMention") : t("mentionAgain")}
              </Action>
            </>
          )}
          {fact.status === "closed" && (
            <>
              <Action onClick={() => setFixing(true)}>{t("fix")}</Action>
              <Action onClick={() => restore.mutate()} disabled={busy}>
                {t("restore")}
              </Action>
            </>
          )}
        </span>
      )}
      <ErrorLine error={wrong.error ?? mention.error ?? restore.error} />
    </ItemShell>
  );
}

/** An episode: close or reopen it, or correct what happened. */
export function EpisodeItem({ episode }: { episode: UsedEpisodeOut }) {
  const t = useTranslations("chat.used");
  const uid = useId();
  const invalidate = useInvalidate();
  const [editing, setEditing] = useState(false);
  const [what, setWhat] = useState(episode.what ?? "");
  const save = useMutation({
    mutationFn: (body: { status?: "open" | "closed"; what?: string }) => updateEpisode(episode.id, body),
    onSuccess: () => {
      setEditing(false);
      invalidate(episodeKeys.all);
    },
  });
  if (episode.status === "gone") {
    return (
      <ItemShell dim testId="used-episode">
        <p className="italic">{t("episodeGone")}</p>
      </ItemShell>
    );
  }
  const closed = episode.status === "closed";
  return (
    <ItemShell dim={closed} testId="used-episode">
      <p className="break-words">
        <span className="font-medium">{episode.title}</span>
        {episode.happened_at && <span className="text-muted-foreground"> · {episode.happened_at}</span>}
        {closed && <span className="text-muted-foreground"> · {t("episodeClosed")}</span>}
      </p>
      {editing ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (what.trim()) save.mutate({ what: what.trim() });
          }}
          className="flex gap-2"
        >
          <label htmlFor={`${uid}-what`} className="sr-only">
            {t("episodeEdit")}
          </label>
          <textarea id={`${uid}-what`} rows={2} value={what} onChange={(e) => setWhat(e.target.value)} className={fieldClass} autoFocus />
          <Button type="submit" size="sm" className="h-9 self-end" disabled={save.isPending || !what.trim()}>
            {t("save")}
          </Button>
        </form>
      ) : (
        <p className="line-clamp-3 break-words whitespace-pre-wrap">{episode.what}</p>
      )}
      <span className="flex flex-wrap gap-x-3">
        <Action onClick={() => save.mutate({ status: closed ? "open" : "closed" })} disabled={save.isPending}>
          {closed ? t("episodeOpen") : t("episodeClose")}
        </Action>
        <Action onClick={() => (setWhat(episode.what ?? ""), setEditing((v) => !v))}>{editing ? t("skip") : t("episodeEdit")}</Action>
      </span>
      <ErrorLine error={save.error} />
    </ItemShell>
  );
}

/** A help rule («как мне помогать»): switch it off, or back on. */
export function PreferenceItem({ pref }: { pref: UsedPreferenceOut }) {
  const t = useTranslations("chat.used");
  const invalidate = useInvalidate();
  const toggle = useMutation({
    mutationFn: (status: "active" | "off") => updateHelpPreference(pref.id, { status }),
    onSuccess: () => invalidate(helpKeys.all),
  });
  if (pref.status === "gone") {
    return (
      <ItemShell dim testId="used-pref">
        <p className="italic">{t("prefGone")}</p>
      </ItemShell>
    );
  }
  const off = pref.status === "off";
  return (
    <ItemShell dim={off} testId="used-pref">
      <p className="break-words">
        {pref.text}
        {off && <span className="text-muted-foreground"> · {t("prefIsOff")}</span>}
      </p>
      <span>
        <Action onClick={() => toggle.mutate(off ? "active" : "off")} disabled={toggle.isPending}>
          {off ? t("prefOn") : t("prefOff")}
        </Action>
      </span>
      <ErrorLine error={toggle.error} />
    </ItemShell>
  );
}

/** A pattern from the nightly tidy-up the owner accepted: «Неверно» rejects it (never shown or proposed again), «Вернуть» accepts it back. */
export function ObservationItem({ observation }: { observation: UsedObservationOut }) {
  const t = useTranslations("chat.used");
  const invalidate = useInvalidate();
  const decide = useMutation({
    mutationFn: (accept: boolean) => decideObservation(observation.id, accept),
    onSuccess: () => invalidate(sleepKeys.all),
  });
  if (observation.status === "gone") {
    return (
      <ItemShell dim testId="used-observation">
        <p className="italic">{t("observationGone")}</p>
      </ItemShell>
    );
  }
  const off = observation.status === "rejected";
  return (
    <ItemShell dim={off} testId="used-observation">
      <p className="break-words">
        <span className={cn(off && "line-through")}>{observation.text}</span>
        {off && <span className="text-muted-foreground"> · {t("observationOff")}</span>}
      </p>
      <span>
        <Action onClick={() => decide.mutate(off)} disabled={decide.isPending}>
          {off ? t("observationBack") : t("observationWrong")}
        </Action>
      </span>
      <ErrorLine error={decide.error} />
    </ItemShell>
  );
}
