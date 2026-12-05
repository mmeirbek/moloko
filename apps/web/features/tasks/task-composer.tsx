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

import { Play, RotateCcw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { useComposerAttachments } from "@/features/chat/attachments";
import { Composer } from "@/features/chat/composer";
import { useChatThread } from "@/features/chat/use-chat-thread";
import { useVoiceMode } from "@/features/voice/conversation/use-voice-mode";
import type { VoiceMessage } from "@/features/voice/mic-button";
import { agentKeys, cancelTask, continueTask, messageTaskAgent, retryTask, taskKeys, uploadTaskFile } from "@/lib/api/agents";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";

import { ACTIVE_TASK } from "./task-control";
import { withTaskFiles, type TaskMessage } from "./task-files";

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

/** Modes where the text is a note to the task (it is not finished). */
const NOTE_MODES = new Set<ComposerMode>(["message", "orchestrator", "inLine"]);
const NONE: ThreadMessageLike[] = [];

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
 * cancels the task. A stopped task continues from where it stopped with the text; after a
 * result the text is the owner's reply and the agent goes on from its answer (a new attempt,
 * opened right away). Files — the button, a paste, a drop, as in the chat — land in the task's
 * folder at once, the text names them, and the photos go to the agent's model with it. Voice
 * mode talks in the chat the task came from, when it came from one.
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
  const [uploadError, setUploadError] = useState<unknown>(null);
  const files = useComposerAttachments({ upload: (file, opts) => uploadTaskFile(task.id, file, opts) });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: taskKeys.all });
    void queryClient.invalidateQueries({ queryKey: agentKeys.all });
  };
  const open = (next: TaskOut) => {
    refresh();
    router.push(taskHref(next));
  };
  const message = useMutation({
    mutationFn: ({ body, pictures }: TaskMessage) => messageTaskAgent(task.id, body, pictures),
    onSuccess: () => {
      setSent(true);
      void queryClient.invalidateQueries({ queryKey: taskKeys.events(task.id) });
    },
    onError: (_e, { body }) => setDraft(body),
  });
  const goOn = useMutation({
    mutationFn: ({ body, pictures }: TaskMessage) => continueTask(task.id, body, pictures),
    onSuccess: open,
    onError: (_e, { body }) => setDraft(body),
  });
  const over = useMutation({ mutationFn: () => retryTask(task.id), onSuccess: open });
  const stop = useMutation({ mutationFn: () => cancelTask(task.id), onSuccess: refresh });
  const busy = message.isPending || goOn.isPending || over.isPending;
  const error = message.error ?? goOn.error ?? over.error ?? stop.error ?? uploadError;

  /** Sends the text with the files uploaded for it (waits for those still going up). */
  async function send(body: string) {
    const kept = await files.take();
    const out = withTaskFiles(body, kept, (paths) => t("filesNote", { paths }));
    if (!out.body) return;
    const mutation = note ? message : goOn;
    mutation.mutate(out, { onError: () => files.restore(kept) });
  }

  /** A recording: its file goes to the task's folder, its words are the note. */
  async function sendVoice(voice: VoiceMessage) {
    setUploadError(null);
    try {
      const saved = await uploadTaskFile(task.id, new File([voice.audio], voice.filename, { type: voice.audio.type }));
      await send(`${t("voiceNote", { path: saved.path })}\n${voice.text}`);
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
    if (busy) {
      setDraft(body); // not now (still sending): the text stays
      return;
    }
    setSent(false);
    void send(body);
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
      <div
        className="relative flex flex-col gap-1.5"
        data-testid={mode === "message" ? "message-agent" : mode === "continue" ? "continue-task" : `composer-${mode}`}
        {...files.dropProps}
      >
        {files.dropOverlay}
        {mode === "continue" && (
          // Where the agent stopped: go on as it was, or from the very beginning.
          <div className="flex flex-wrap gap-1.5">
            <Button type="button" size="sm" variant="outline" onClick={() => goOn.mutate({ body: "", pictures: [] })} disabled={busy}>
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
          attach={files.button({ disabled: busy })}
          onAttach={files.pick}
          chips={files.chips}
          onPaste={files.onPaste}
          onVoice={sendVoice}
          onVoiceMode={chatId && voice.available ? voice.open : undefined}
        />
        {/* the placeholder says it already; the longer hint only where there is room */}
        {files.notice}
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
