"use client";

import {
  AssistantRuntimeProvider,
  useAui,
  useExternalStoreRuntime,
  type AppendMessage,
  type ThreadMessageLike,
} from "@assistant-ui/react";
import type { TaskOut } from "@moloko/shared-types";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Loader2, Paperclip, Play, RotateCcw, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { Composer } from "@/features/chat/composer";
import { useChatThread } from "@/features/chat/use-chat-thread";
import { useVoiceMode } from "@/features/voice/conversation/use-voice-mode";
import type { VoiceMessage } from "@/features/voice/mic-button";
import { agentKeys, cancelTask, continueTask, messageTaskAgent, retryTask, taskKeys, uploadTaskFile } from "@/lib/api/agents";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";

import { ACTIVE_TASK } from "./task-control";

/** What the message box does for a task in this state. */
export type ComposerMode = "message" | "continue" | "reply" | "orchestrator" | "inLine" | null;

export function composerMode(
  task: Pick<TaskOut, "status" | "parent_task_id" | "status_reason">,
  agentType: string | undefined,
): ComposerMode {
  // Waiting for its busy agent: it starts by itself (or the owner cancels it).
  if (task.status === "created") return task.status_reason === "waiting_for_agent" ? "inLine" : null;
  if (ACTIVE_TASK.has(task.status)) return agentType === "orchestrator" ? "orchestrator" : "message";
  if (task.parent_task_id) return null; // a part is continued through the whole task
  if (task.status === "failed" || task.status === "cancelled") return "continue";
  if (task.status === "completed") return "reply";
  return null;
}

/** Modes where the text is a note to the task (it is not finished): files can go with it. */
const NOTE_MODES = new Set<ComposerMode>(["message", "orchestrator", "inLine"]);
const NONE: ThreadMessageLike[] = [];

type Pending = { key: string; name: string; path?: string };

/** Puts the text back when the server did not take it. */
function DraftRestorer({ draft, onRestored }: { draft: string | null; onRestored: () => void }) {
  const aui = useAui();
  useEffect(() => {
    if (draft === null) return;
    if (!aui.composer().getState().text) aui.composer().setText(draft);
    onRestored();
  }, [aui, draft, onRestored]);
  return null;
}

/**
 * The task's message box — the chat's own box (#120), on a small runtime of its own. Until the
 * task ends the text is a note to it — read before the agent's next step, first thing when a
 * task in line starts, by every part at work plus the Orchestrator for a plan — and «stop»
 * cancels the task; files land in the task's folder and the note names them. A stopped task
 * continues from where it stopped with the text; after a result the text is the owner's reply
 * and the agent goes on from its answer (a new attempt, opened right away). Voice mode talks in
 * the chat the task came from, when it came from one.
 */
export function TaskComposer({ task, chatId }: { task: TaskOut; chatId?: string | null }) {
  const t = useTranslations("tasks.composer");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const router = useRouter();
  const agentType = useRealtimeStore((s) => (task.agent_id ? s.agents[task.agent_id]?.agent_type : undefined));
  const mode = composerMode(task, agentType);
  const note = NOTE_MODES.has(mode);
  const [sent, setSent] = useState(false);
  const [draft, setDraft] = useState<string | null>(null);
  const clearDraft = useCallback(() => setDraft(null), []);
  const [files, setFiles] = useState<Pending[]>([]);
  const [uploadError, setUploadError] = useState<unknown>(null);
  const picker = useRef<HTMLInputElement>(null);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: taskKeys.all });
    void queryClient.invalidateQueries({ queryKey: agentKeys.all });
  };
  const open = (next: TaskOut) => {
    refresh();
    router.push(taskHref(next));
  };
  const message = useMutation({
    mutationFn: (body: string) => messageTaskAgent(task.id, body),
    onSuccess: () => {
      setFiles([]);
      setSent(true);
      void queryClient.invalidateQueries({ queryKey: taskKeys.events(task.id) });
    },
    onError: (_e, body) => setDraft(body),
  });
  const goOn = useMutation({ mutationFn: (body: string) => continueTask(task.id, body), onSuccess: open, onError: (_e, body) => setDraft(body) });
  const over = useMutation({ mutationFn: () => retryTask(task.id), onSuccess: open });
  const stop = useMutation({ mutationFn: () => cancelTask(task.id), onSuccess: refresh });
  const busy = message.isPending || goOn.isPending || over.isPending;
  const error = message.error ?? goOn.error ?? over.error ?? stop.error ?? uploadError;

  /** Files go up at once (to the task's folder); the note sent next names them. */
  function attach(list: FileList | null) {
    setUploadError(null);
    for (const file of Array.from(list ?? [])) {
      const key = `${file.name}-${file.size}-${Math.random()}`;
      setFiles((cur) => [...cur, { key, name: file.name }]);
      uploadTaskFile(task.id, file)
        .then((saved) => setFiles((cur) => cur.map((f) => (f.key === key ? { ...f, path: saved.path } : f))))
        .catch((e: unknown) => {
          setUploadError(e);
          setFiles((cur) => cur.filter((f) => f.key !== key));
        });
    }
    if (picker.current) picker.current.value = "";
  }
  const withFiles = (body: string) => {
    const paths = files.flatMap((f) => (f.path ? [f.path] : []));
    if (paths.length === 0) return body;
    const filesNote = t("filesNote", { paths: paths.join(", ") });
    return body ? `${body}\n\n${filesNote}` : filesNote;
  };

  /** A recording: its file goes to the task's folder, its words are the note. */
  async function sendVoice(voice: VoiceMessage) {
    if (!note) {
      goOn.mutate(voice.text);
      return;
    }
    setUploadError(null);
    try {
      const saved = await uploadTaskFile(task.id, new File([voice.audio], voice.filename, { type: voice.audio.type }));
      message.mutate(withFiles(`${t("voiceNote", { path: saved.path })}\n${voice.text}`));
    } catch (e) {
      setUploadError(e);
      setDraft(voice.text); // the words are not lost
    }
  }

  function submit(m: AppendMessage) {
    const body = m.content
      .map((part) => (part.type === "text" ? part.text : ""))
      .join("")
      .trim();
    if (!body && files.length === 0) return;
    if (busy || files.some((f) => !f.path)) {
      setDraft(body); // not now (still sending, files still going up): the text stays
      return;
    }
    setSent(false);
    if (note) message.mutate(withFiles(body));
    else goOn.mutate(body);
  }
  // While the task works the box stays usable: every send goes to it as a note.
  const submitRef = useRef(submit);
  useEffect(() => {
    submitRef.current = submit;
  });
  const queue = useMemo(
    () => ({
      items: [],
      steerItems: [],
      enqueue: (m: AppendMessage) => submitRef.current(m),
      steer: (m: AppendMessage) => submitRef.current(m),
      move: () => {},
      edit: () => {},
      remove: () => {},
    }),
    [],
  );
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: NONE,
    isRunning: note,
    convertMessage: (m) => m,
    queue,
    onNew: async (m: AppendMessage) => submitRef.current(m),
    onEdit: async (m: AppendMessage) => submitRef.current(m),
    onCancel: async () => stop.mutate(),
  });

  const linked = useChatThread(chatId ?? "");
  const voice = useVoiceMode({ chatId: chatId ?? "", thread: linked, model: null, title: task.title });

  if (!mode) return null;
  const sendLabel = note ? t("send") : mode === "continue" ? t("continue") : t("reply");
  const sentLabel = mode === "inLine" ? t("sentInLine") : mode === "orchestrator" ? t("sentOrchestrator") : t("sent");

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <div className="flex flex-col gap-1.5" data-testid={mode === "message" ? "message-agent" : mode === "continue" ? "continue-task" : `composer-${mode}`}>
        {mode === "continue" && (
          // Where the agent stopped: go on as it was, or from the very beginning.
          <div className="flex flex-wrap gap-1.5">
            <Button type="button" size="sm" variant="outline" onClick={() => goOn.mutate("")} disabled={busy}>
              <Play /> {t("continueAsIs")}
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => over.mutate()} disabled={busy}>
              <RotateCcw /> {t("startOver")}
            </Button>
          </div>
        )}
        <Composer
          agents={false}
          mentions={false}
          disabled={busy}
          placeholder={t(`placeholder.${mode}`)}
          placeholderShort={t(`short.${mode}`)}
          sendLabel={sendLabel}
          stopLabel={t("stop")}
          attach={
            note ? (
              <>
                <input ref={picker} type="file" multiple hidden onChange={(e) => attach(e.target.files)} data-testid="task-file-input" />
                <Button type="button" size="icon" variant="ghost" aria-label={t("attach")} title={t("attach")} onClick={() => picker.current?.click()}>
                  <Paperclip />
                </Button>
              </>
            ) : undefined
          }
          onAttach={note ? () => picker.current?.click() : undefined}
          chips={
            files.length > 0 ? (
              <ul className="flex flex-wrap gap-1 px-3 pt-3" aria-label={t("attach")}>
                {files.map((f) => (
                  <li key={f.key} className="inline-flex items-center gap-1 bg-muted px-2 py-1 text-xs pixel-frame" data-attachment={f.name}>
                    {f.path ? <Paperclip className="size-3" aria-hidden /> : <Loader2 className="size-3 animate-spin" aria-label={t("uploading")} />}
                    <span className="max-w-48 truncate">{f.name}</span>
                    <button
                      type="button"
                      aria-label={`${t("removeFile")}: ${f.name}`}
                      className="relative hit-area -mr-1 flex size-5 items-center justify-center text-muted-foreground hover:text-foreground"
                      onClick={() => setFiles((cur) => cur.filter((x) => x.key !== f.key))}
                    >
                      <X className="size-3" />
                    </button>
                  </li>
                ))}
              </ul>
            ) : undefined
          }
          onVoice={sendVoice}
          onVoiceMode={chatId && voice.available ? voice.open : undefined}
        />
        {/* the placeholder says it already; the longer hint only where there is room */}
        <p className="hidden px-4 text-xs text-muted-foreground sm:block">{t(`hint.${mode}`)}</p>
        {sent && note && (
          <p role="status" className="px-4 text-xs text-muted-foreground">
            {sentLabel}
          </p>
        )}
        {Boolean(error) && (
          <p role="alert" className="px-4 text-xs text-destructive">
            {toMessage(error).message}
          </p>
        )}
        <DraftRestorer draft={draft} onRestored={clearDraft} />
        {voice.screen}
      </div>
    </AssistantRuntimeProvider>
  );
}
