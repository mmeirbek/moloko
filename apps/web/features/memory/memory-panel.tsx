"use client";

import type { MemoryOut, MemoryType } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Eye, EyeOff, History, Pencil, Pin, PinOff, Plus, RotateCcw, Sparkles, Terminal, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useConfirm } from "@/components/ui/confirm";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { systemLimits, systemLimitsKey } from "@/lib/api/agents";
import {
  agentMemoryContext,
  createMemory,
  deleteMemory,
  getLearning,
  listMemories,
  memoryKeys,
  memoryRevisions,
  setLearning,
  undoLearned,
  updateMemory,
  type MemoryScope,
} from "@/lib/api/memories";
import { cn } from "@/lib/utils";
import { EmptyState } from "@/features/mascot/empty-state";
import { ErrorState, LoadingState } from "@/features/system/query-state";

const textareaClass = "bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken";

/** Which memory types can be added in a scope (same rules as the API). */
export function typesFor(scope: MemoryScope): MemoryType[] {
  return "agentId" in scope ? ["agent", "project", "task_context", "conversation_context"] : ["user", "project"];
}

function MemoryEditor({ scope, memory, onDone }: { scope: MemoryScope; memory?: MemoryOut; onDone: () => void }) {
  const t = useTranslations("memory");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const limits = useQuery({ queryKey: systemLimitsKey, queryFn: ({ signal }) => systemLimits(signal) });
  const [type, setType] = useState<MemoryType>((memory?.memory_type as MemoryType) ?? typesFor(scope)[0]);
  const [title, setTitle] = useState(memory?.title ?? "");
  const [content, setContent] = useState(memory?.content ?? "");
  const [project, setProject] = useState(memory?.project ?? "");
  const [pinned, setPinned] = useState(memory?.pinned ?? false);
  const max = limits.data?.memory_entry_max_chars;
  const tooLong = max !== undefined && content.trim().length > max;
  const needsProject = type === "project" && !project.trim();
  const valid = Boolean(title.trim() && content.trim()) && !tooLong && !needsProject;

  const save = useMutation({
    mutationFn: () =>
      memory
        ? updateMemory(memory.id, {
            title: title.trim(),
            content,
            pinned,
            ...(memory.memory_type === "project" ? { project: project.trim() } : {}),
          })
        : createMemory({
            memory_type: type,
            agent_id: "agentId" in scope && type !== "user" ? scope.agentId : null,
            project: type === "project" ? project.trim() : null,
            title: title.trim(),
            content,
            pinned,
          }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: memoryKeys.all });
      onDone();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    if (valid) save.mutate();
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 bg-surface p-4 pixel-frame">
      {!memory && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-type`}>{t("type")}</Label>
          <select
            id={`${uid}-type`}
            value={type}
            onChange={(e) => setType(e.target.value as MemoryType)}
            className="h-10 bg-background px-2 text-sm pixel-frame pixel-sunken"
          >
            {typesFor(scope).map((ty) => (
              <option key={ty} value={ty}>
                {t(`types.${ty}`)}
              </option>
            ))}
          </select>
        </div>
      )}
      {(type === "project" || memory?.memory_type === "project") && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-project`}>{t("project")}</Label>
          <Input id={`${uid}-project`} value={project} maxLength={100} onChange={(e) => setProject(e.target.value)} />
        </div>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("title")}</Label>
        <Input id={`${uid}-title`} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} autoFocus />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-content`}>{t("content")}</Label>
        <textarea
          id={`${uid}-content`}
          rows={5}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          className={textareaClass}
          aria-invalid={tooLong}
        />
        {max !== undefined && (
          <p className={cn("text-xs", tooLong ? "text-destructive" : "text-muted-foreground")}>
            {t("chars", { count: content.trim().length, max })}
          </p>
        )}
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={pinned} onChange={(e) => setPinned(e.target.checked)} />
        {t("pinned")}
      </label>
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

function Revisions({ memoryId }: { memoryId: string }) {
  const t = useTranslations("memory");
  const format = useFormatter();
  const revisions = useQuery({
    queryKey: memoryKeys.revisions(memoryId),
    queryFn: ({ signal }) => memoryRevisions(memoryId, signal),
  });
  return (
    <ol className="flex flex-col gap-2 border-l pl-3 text-sm" aria-label={t("history")}>
      {revisions.data?.map((r) => (
        <li key={r.revision}>
          <p className="text-xs text-muted-foreground">
            {t("version", { n: r.revision })} ·{" "}
            {format.dateTime(new Date(r.created_at), { dateStyle: "short", timeStyle: "short" })}
          </p>
          <p className="font-medium">{r.title}</p>
          <p className="whitespace-pre-wrap text-muted-foreground">{r.content}</p>
        </li>
      ))}
    </ol>
  );
}

function MemoryItem({ memory, scope }: { memory: MemoryOut; scope: MemoryScope }) {
  const t = useTranslations("memory");
  const confirm = useConfirm();
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [history, setHistory] = useState(false);
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: memoryKeys.all });
  const pin = useMutation({
    mutationFn: () => updateMemory(memory.id, { pinned: !memory.pinned }),
    onSuccess: invalidate,
  });
  // "Don't mention" (set from an answer's «Что я использовал»): known, never brought up by itself.
  const mention = useMutation({
    mutationFn: () => updateMemory(memory.id, { mention: !memory.mention }),
    onSuccess: invalidate,
  });
  const remove = useMutation({ mutationFn: () => deleteMemory(memory.id), onSuccess: invalidate });
  const undo = useMutation({ mutationFn: () => undoLearned(memory.id), onSuccess: invalidate });
  const error = pin.error ?? mention.error ?? remove.error ?? undo.error;
  const past = memory.valid_to != null;
  // Learned in the background, merged at night, or saved by the chat mid-answer: all undoable.
  const learned = ["learned", "chat", "sleep"].includes(memory.created_by);
  // Saved by the coding agent over the IDE bridge: shown as such, undoable like the above.
  const fromIde = memory.created_by === "ide";
  // Undo: a current learned fact (and what it replaced comes back), or a fact moloko closed.
  const canUndo = ((learned || fromIde) && !past) || (past && !memory.superseded_by);

  if (editing) return <MemoryEditor scope={scope} memory={memory} onDone={() => setEditing(false)} />;
  return (
    <li
      className={cn("flex flex-col gap-2 p-4", past && "opacity-60")}
      data-memory-id={memory.id}
      data-past={past || undefined}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 font-medium">
            {memory.pinned && <Pin className="size-3.5 shrink-0" aria-label={t("pinned")} />}
            <span className="truncate">{memory.title}</span>
          </p>
          <p className="text-xs text-muted-foreground">
            {t(`types.${memory.memory_type as MemoryType}`)}
            {memory.project ? ` · ${memory.project}` : ""} · {t("version", { n: memory.revision })} ·{" "}
            {format.dateTime(new Date(memory.updated_at), { dateStyle: "short", timeStyle: "short" })}
          </p>
          {(learned || fromIde || past || !memory.mention) && (
            <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
              {!memory.mention && (
                <span className="inline-flex items-center gap-1" data-testid="memory-muted">
                  <EyeOff className="size-3.5" aria-hidden /> {t("muted")}
                </span>
              )}
              {learned && (
                <span className="inline-flex items-center gap-1" data-testid="memory-learned">
                  <Sparkles className="size-3.5" aria-hidden /> {t("learned")}
                </span>
              )}
              {fromIde && (
                <span className="inline-flex items-center gap-1" data-testid="memory-from-ide">
                  <Terminal className="size-3.5" aria-hidden /> {t("fromIde")}
                </span>
              )}
              {past && (
                <span>
                  {t("pastSince", { date: format.dateTime(new Date(memory.valid_to!), { dateStyle: "medium" }) })}
                </span>
              )}
            </p>
          )}
        </div>
        <div className="flex gap-1">
          {canUndo && (
            <Button
              size="icon"
              variant="ghost"
              aria-label={past ? t("undoClose") : fromIde ? t("undoIde") : t("undoLearned")}
              title={past ? t("undoClose") : fromIde ? t("undoIde") : t("undoLearned")}
              disabled={undo.isPending}
              onClick={() => undo.mutate()}
            >
              <RotateCcw />
            </Button>
          )}
          <Button size="icon" variant="ghost" aria-label={t("edit")} onClick={() => setEditing(true)}>
            <Pencil />
          </Button>
          {!past && (
            <Button
              size="icon"
              variant="ghost"
              aria-label={memory.mention ? t("mentionOff") : t("mentionOn")}
              title={memory.mention ? t("mentionOff") : t("mentionOn")}
              aria-pressed={!memory.mention}
              disabled={mention.isPending}
              onClick={() => mention.mutate()}
              data-testid="memory-mention"
            >
              {memory.mention ? <EyeOff /> : <Eye />}
            </Button>
          )}
          <Button
            size="icon"
            variant="ghost"
            aria-label={memory.pinned ? t("unpin") : t("pin")}
            onClick={() => pin.mutate()}
          >
            {memory.pinned ? <PinOff /> : <Pin />}
          </Button>
          {memory.revision > 1 && (
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("history")}
              aria-expanded={history}
              onClick={() => setHistory((v) => !v)}
            >
              <History />
            </Button>
          )}
          <Button
            size="icon"
            variant="ghost"
            aria-label={t("forget")}
            disabled={remove.isPending}
            onClick={async () => {
              if (await confirm({ title: t("forgetConfirm", { title: memory.title }), confirmLabel: t("forget"), destructive: true }))
                remove.mutate();
            }}
          >
            <Trash2 />
          </Button>
        </div>
      </div>
      <p className="text-sm whitespace-pre-wrap">{memory.content}</p>
      {history && <Revisions memoryId={memory.id} />}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </li>
  );
}

/** What the agent's prompt really receives from memory, and how much of the budget it uses. */
export function MemoryContextPreview({ agentId }: { agentId: string }) {
  const t = useTranslations("memory.context");
  const ctx = useQuery({
    queryKey: memoryKeys.context(agentId),
    queryFn: ({ signal }) => agentMemoryContext(agentId, signal),
  });
  if (!ctx.data) return null;
  const { enabled, chars, max_chars, included, omitted, text } = ctx.data;
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-dashed p-4 text-sm" data-testid="memory-context">
      {!enabled ? (
        <p className="text-muted-foreground">{t("disabled")}</p>
      ) : (
        <>
          <p>{t("summary", { included: included.length, chars, max: max_chars })}</p>
          {omitted.length > 0 && (
            <p className="text-amber-700 dark:text-amber-300">{t("omitted", { count: omitted.length })}</p>
          )}
          {text && (
            <details>
              <summary className="cursor-pointer text-muted-foreground">{t("show")}</summary>
              <pre className="mt-2 max-h-80 overflow-auto bg-muted p-3 text-xs whitespace-pre-wrap">
                {text}
              </pre>
            </details>
          )}
        </>
      )}
    </div>
  );
}

/** Settings → Memory: moloko learns facts about the owner from chats (Sprint 11). */
function LearningSwitch() {
  const t = useTranslations("memory");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const learning = useQuery({ queryKey: memoryKeys.learning, queryFn: ({ signal }) => getLearning(signal) });
  const save = useMutation({
    mutationFn: (enabled: boolean) => setLearning(enabled),
    onSuccess: (data) => queryClient.setQueryData(memoryKeys.learning, data),
  });
  if (!learning.data) return null;
  const { enabled, available } = learning.data;
  return (
    <div className="flex flex-col gap-1 rounded-xl border border-dashed p-3 text-sm">
      <label className="flex items-center gap-2 font-medium">
        <input
          type="checkbox"
          checked={enabled && available}
          disabled={!available || save.isPending}
          onChange={(e) => save.mutate(e.target.checked)}
          data-testid="memory-learning"
        />
        <Sparkles className="size-4" aria-hidden /> {t("learning")}
      </label>
      <p className="text-xs text-muted-foreground">{available ? t("learningHint") : t("learningOff")}</p>
      {save.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
    </div>
  );
}

export function MemoryPanel({ scope }: { scope: MemoryScope }) {
  const t = useTranslations("memory");
  const [adding, setAdding] = useState(false);
  const [showPast, setShowPast] = useState(false);
  const memories = useQuery({
    queryKey: memoryKeys.list(scope, showPast),
    queryFn: ({ signal }) => listMemories(scope, signal, showPast),
  });
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="max-w-prose text-sm text-muted-foreground">
          {"agentId" in scope ? t("agentIntro") : t("sharedIntro")}
        </p>
        {!adding && (
          <Button onClick={() => setAdding(true)}>
            <Plus /> {t("add")}
          </Button>
        )}
      </div>
      {"agentId" in scope ? <MemoryContextPreview agentId={scope.agentId} /> : <LearningSwitch />}
      <label className="flex items-center gap-2 self-start text-sm text-muted-foreground">
        <input type="checkbox" checked={showPast} onChange={(e) => setShowPast(e.target.checked)} />
        {t("showPast")}
      </label>
      {adding && <MemoryEditor scope={scope} onDone={() => setAdding(false)} />}
      {memories.isPending && <LoadingState />}
      {memories.isError && !memories.data && <ErrorState error={memories.error} onRetry={() => memories.refetch()} />}
      <ul className="flex flex-col divide-y divide-(--glass-line) overflow-hidden rounded-xl bg-surface pixel-frame empty:hidden">
        {memories.data?.map((m) => (
          <MemoryItem key={m.id} memory={m} scope={scope} />
        ))}
      </ul>
      {memories.data?.length === 0 && !adding && (
        <EmptyState title={t("empty")} mood="sleep" className="rounded-2xl border border-dashed" />
      )}
    </div>
  );
}
