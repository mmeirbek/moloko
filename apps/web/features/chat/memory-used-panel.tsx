"use client";

import type { MemoryOpOut, MessageOut, RecalledSourceOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, type ReactNode } from "react";

import { Brain, ChevronDown, Pencil, RotateCcw, Search, X } from "@/components/icons";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { chatKeys } from "@/lib/api/chat";
import { memoryKeys, memoryUsed, undoAnswerMemory, undoLearned } from "@/lib/api/memories";
import { cn } from "@/lib/utils";

import { EpisodeItem, FactItem, ItemShell, ObservationItem, PreferenceItem } from "./memory-used-items";
import { splitOps, undoable, usedSummary, type UsedKind } from "./memory-used";
import { opLabel } from "./memory-ops";
import { recallHref, recallKind } from "./recall";

const OP_ICONS = { searching: Search, searched: Search, remembered: Brain, corrected: Pencil, forgot: X, other: Brain };

/** The anchor of source n under an answer: where a [n] in its text leads. */
export const usedAnchor = (messageId: string, n: number) => `used-${messageId}-${n}`;

/**
 * «Что я использовал» under an answer (memory v3): the memory changes it made, each with its
 * undo, always in sight; then one collapsed line — "3 факта · профиль · 1 событие" — that opens
 * the facts, profile blocks, episodes, help rules and past chats it was shown, each with its
 * one-tap fix. Searches it ran are one line inside. `focus` = a cited [n] to bring into view.
 */
export function MemoryUsedPanel({
  message,
  open,
  onOpenChange,
  focus,
}: {
  message: MessageOut;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  focus: { n: number; at: number } | null;
}) {
  const t = useTranslations("chat.used");
  const used = message.memory_used;
  const parts = usedSummary(used);
  const { searches, changes } = splitOps(used?.ops);
  const running = message.status === "streaming";
  const items = useQuery({
    queryKey: memoryKeys.used(message.id),
    queryFn: ({ signal }) => memoryUsed(message.id, signal),
    enabled: open && Boolean(used?.facts?.length || used?.episodes?.length || used?.prefs?.length || used?.observations?.length),
  });

  useEffect(() => {
    if (!open || !focus) return;
    const el = document.getElementById(usedAnchor(message.id, focus.n));
    if (!el) return;
    el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    el.focus({ preventScroll: true });
  }, [open, focus, message.id, items.data]);

  // An older answer stored only recall (before memory_used existed).
  const recall = used?.recall ?? message.recalled_sources ?? [];
  const summary = parts.length > 0 ? parts : recall.length > 0 ? [{ kind: "recall" as UsedKind, count: recall.length }] : [];
  if (summary.length === 0 && changes.length === 0 && searches.length === 0) return null;

  return (
    <div className="flex flex-col items-start gap-1.5 text-xs text-muted-foreground" data-testid="memory-used">
      {running && searches.length > 0 && changes.length === 0 && <OpLine op={searches[searches.length - 1]!} running />}
      {changes.length > 0 && <Changes message={message} ops={changes} />}
      {(summary.length > 0 || (searches.length > 0 && !running)) && (
        <button
          type="button"
          className="relative hit-area inline-flex max-w-full items-center gap-1.5 text-left hover:text-foreground"
          aria-expanded={open}
          onClick={() => onOpenChange(!open)}
          data-testid="memory-used-toggle"
        >
          <Brain className="size-3.5 shrink-0" aria-hidden />
          <span className="min-w-0">
            <span className="font-medium">{t("title")}</span>
            {summary.map((p) => (
              <span key={p.kind}> · {t(`parts.${p.kind}`, { count: p.count })}</span>
            ))}
          </span>
          <ChevronDown className={cn("size-3.5 shrink-0 transition-transform", open && "rotate-180")} aria-hidden />
        </button>
      )}
      {open && (
        <div className="flex w-full flex-col gap-2 bg-surface p-2 pixel-frame" data-testid="memory-used-list">
          {items.isPending && items.fetchStatus !== "idle" && <p className="px-1">{t("loading")}</p>}
          {items.error && <ErrorText error={items.error} />}
          {items.data && items.data.facts && items.data.facts.length > 0 && (
            <Section title={t("sections.facts")}>
              {items.data.facts.map((f) => (
                <FactItem key={f.id} fact={f} anchor={usedAnchor(message.id, f.n)} />
              ))}
            </Section>
          )}
          {used?.profile && used.profile.length > 0 && <ProfileBlocks keys={used.profile} />}
          {items.data?.episodes && items.data.episodes.length > 0 && (
            <Section title={t("sections.episodes")}>
              {items.data.episodes.map((e) => (
                <EpisodeItem key={e.id} episode={e} />
              ))}
            </Section>
          )}
          {items.data?.prefs && items.data.prefs.length > 0 && (
            <Section title={t("sections.prefs")}>
              {items.data.prefs.map((p) => (
                <PreferenceItem key={p.id} pref={p} />
              ))}
            </Section>
          )}
          {items.data?.observations && items.data.observations.length > 0 && (
            <Section title={t("sections.observations")}>
              {items.data.observations.map((o) => (
                <ObservationItem key={o.id} observation={o} />
              ))}
            </Section>
          )}
          {recall.length > 0 && (
            <Section title={t("sections.recall")}>
              {recall.map((s) => (
                <RecallItem key={`${s.type}-${s.id}`} source={s} anchor={s.n != null ? usedAnchor(message.id, s.n) : undefined} />
              ))}
            </Section>
          )}
          {searches.length > 0 && (
            <p className="flex items-start gap-1.5 px-1">
              <Search className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span className="min-w-0 break-words">{t("searched", { queries: searches.map((s) => `«${s.title}»`).join(", ") })}</span>
            </p>
          )}
          <Link href="/settings/memory#memory" className="self-start px-1 underline-offset-2 hover:underline">
            {t("settings")}
          </Link>
        </div>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-0.5">
      <h4 className="px-1 font-medium text-foreground">{title}</h4>
      <ul className="flex flex-col">{children}</ul>
    </section>
  );
}

function ErrorText({ error }: { error: unknown }) {
  const toMessage = useErrorMessage();
  return (
    <p role="alert" className="px-1 text-destructive">
      {toMessage(error).message}
    </p>
  );
}

function ProfileBlocks({ keys }: { keys: string[] }) {
  const t = useTranslations("chat.used");
  const tp = useTranslations("ownerProfile.blocks");
  return (
    <Section title={t("sections.profile")}>
      <li className="flex flex-wrap gap-1.5 px-1">
        {keys.map((key) => {
          const label = `${key}.title` as Parameters<typeof tp>[0];
          return (
            <Link key={key} href="/settings/memory#profile" className="bg-background px-1.5 py-0.5 hover:underline pixel-frame">
              {tp.has(label) ? tp(label) : key}
            </Link>
          );
        })}
      </li>
    </Section>
  );
}

function RecallItem({ source, anchor }: { source: RecalledSourceOut; anchor?: string }) {
  const t = useTranslations("chat.memory");
  const format = useFormatter();
  const href = recallHref(source);
  const kind = t(`kinds.${recallKind(source)}`);
  const label = (
    <>
      <span className="break-words text-foreground">{source.title || kind}</span>
      <span>
        {" "}
        · {kind}
        {source.date && ` · ${format.dateTime(new Date(source.date), { dateStyle: "short" })}`}
      </span>
    </>
  );
  return (
    <ItemShell anchor={anchor} number={source.n}>
      {href ? (
        <Link href={href} className="hover:underline">
          {label}
        </Link>
      ) : (
        <p>{label}</p>
      )}
    </ItemShell>
  );
}

function OpLine({ op, running }: { op: MemoryOpOut; running: boolean }) {
  const t = useTranslations("chat.memory.ops");
  const label = opLabel(op, running);
  const Icon = OP_ICONS[label];
  return (
    <span className="inline-flex max-w-full items-center gap-1.5 bg-surface px-2 py-1 pixel-frame">
      <Icon className="size-3.5 shrink-0" aria-hidden />
      <span className="min-w-0 truncate">{label === "searching" ? t("searching") : t(label, { title: op.title })}</span>
    </span>
  );
}

/** What the answer changed in memory: each change with «Отменить», and «Отменить всё» for two or more. */
function Changes({ message, ops }: { message: MessageOut; ops: MemoryOpOut[] }) {
  const t = useTranslations("chat.used");
  const queryClient = useQueryClient();
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: chatKeys.messages(message.conversation_id) });
    void queryClient.invalidateQueries({ queryKey: memoryKeys.all });
  };
  const all = useMutation({ mutationFn: () => undoAnswerMemory(message.id), onSuccess: refresh });
  const pending = undoable(ops);
  return (
    <ul className="flex max-w-full flex-col items-start gap-1.5" data-testid="memory-ops">
      {ops.map((op, i) => (
        <ChangeChip key={op.id ?? `op-${i}`} op={op} onDone={refresh} />
      ))}
      {pending.length > 1 && (
        <li>
          <button
            type="button"
            className="relative hit-area inline-flex items-center gap-1 font-medium text-foreground underline-offset-2 hover:underline disabled:opacity-50"
            disabled={all.isPending}
            onClick={() => all.mutate()}
            data-testid="memory-undo-all"
          >
            <RotateCcw className="size-3" aria-hidden />
            {t("undoAll")}
          </button>
        </li>
      )}
      {all.error && <ErrorText error={all.error} />}
    </ul>
  );
}

function ChangeChip({ op, onDone }: { op: MemoryOpOut; onDone: () => void }) {
  const t = useTranslations("chat.memory.ops");
  const label = opLabel(op, false);
  const Icon = OP_ICONS[label];
  const undo = useMutation({ mutationFn: () => undoLearned(op.undo!), onSuccess: onDone });
  const undone = op.undone || undo.isSuccess;
  return (
    <li className="flex max-w-full flex-col gap-1" data-op={op.op} data-undone={undone || undefined}>
      <span className="inline-flex max-w-full items-center gap-1.5 bg-surface px-2 py-1 pixel-frame">
        <Icon className="size-3.5 shrink-0" aria-hidden />
        <span className={cn("min-w-0 truncate", undone && "line-through")}>{t(label, { title: op.title })}</span>
        {op.undo && !undone && (
          <button
            type="button"
            className="relative hit-area ml-1 inline-flex shrink-0 items-center gap-1 font-medium text-foreground underline-offset-2 hover:underline disabled:opacity-50"
            disabled={undo.isPending}
            onClick={() => undo.mutate()}
          >
            <RotateCcw className="size-3" aria-hidden />
            {t("undo")}
          </button>
        )}
        {undone && <span className="shrink-0">· {t("undone")}</span>}
      </span>
      {undo.error && <ErrorText error={undo.error} />}
    </li>
  );
}
