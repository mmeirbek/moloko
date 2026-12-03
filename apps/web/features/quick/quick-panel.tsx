"use client";

import type { ConversationPage, MessagePage } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { ExternalLink, Send, SquarePen } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { ApprovalCard } from "@/features/approvals/approval-card";
import { usePendingApprovals } from "@/features/approvals/approvals-view";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { MarkdownBody } from "@/features/chat/markdown";
import { useChatThread } from "@/features/chat/use-chat-thread";
import { chatKeys, createChat, listChats } from "@/lib/api/chat";
import { ConnectionDot } from "@/lib/realtime/provider";
import { cn } from "@/lib/utils";

import { lastExchange } from "./desktop";

/** The approvals waiting for the owner; nothing when none wait. */
function QuickApprovals() {
  const t = useTranslations("quick");
  const { pending } = usePendingApprovals();
  if (pending.length === 0) return null;
  return (
    <section aria-labelledby="quick-approvals" className="flex max-h-[45%] min-h-0 flex-col gap-2">
      <h2 id="quick-approvals" className="flex items-center gap-2 font-pixel text-base">
        {t("approvals")}
        <span className="bg-amber-400 px-1.5 font-sans text-xs text-amber-950">{pending.length}</span>
      </h2>
      <div className="flex min-h-0 flex-col gap-4 overflow-y-auto p-(--px)" data-testid="quick-approvals">
        {pending.map((a) => (
          <ApprovalCard key={a.id} approval={a} compact />
        ))}
      </div>
    </section>
  );
}

/** One chat: its last question and answer, and the input for the next one. Without a chat yet
 *  (or after "New chat"), the first question creates one: `onCreated` hands it over together with
 *  the text, and the next mount of this component sends it (`takeFirst`). */
function QuickChat({
  chatId,
  focusKey,
  onCreated,
  takeFirst,
}: {
  chatId: string | null;
  focusKey: number;
  onCreated: (first: string) => void;
  takeFirst: () => string | null;
}) {
  const t = useTranslations("quick");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const thread = useChatThread(chatId ?? "");
  const { send } = thread;
  const { question, answer } = chatId ? lastExchange(thread.messages) : {};

  useEffect(() => {
    input.current?.focus();
  }, [focusKey]);

  const create = useMutation({
    mutationFn: (first: string) => createChat().then((chat) => ({ chat, first })),
    onSuccess: ({ chat, first }) => {
      // On top of the list right away: the window follows the newest chat.
      queryClient.setQueryData<MessagePage>(chatKeys.messages(chat.id), { items: [], next_cursor: null });
      queryClient.setQueryData<ConversationPage>(chatKeys.list, (page) =>
        page ? { ...page, items: [chat, ...page.items] } : page,
      );
      void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      onCreated(first);
    },
    onError: (_error, first) => setText((current) => current || first),
  });

  const deliver = useCallback(
    (value: string) => {
      void send(value, null).then((accepted) => {
        if (!accepted) setText((current) => current || value);
      });
    },
    [send],
  );

  useEffect(() => {
    if (!chatId) return;
    const first = takeFirst();
    if (first) deliver(first);
  }, [chatId, takeFirst, deliver]);

  function submit(e: FormEvent) {
    e.preventDefault();
    const value = text.trim();
    if (!value || thread.isRunning || create.isPending) return;
    setText("");
    if (chatId) deliver(value);
    else create.mutate(value);
  }

  const error = create.error ?? thread.sendError;
  return (
    <>
      <section className="min-h-0 flex-1 overflow-y-auto" aria-live="polite" data-testid="quick-answer">
        {!question && !answer ? (
          <p className="pt-8 text-center text-sm text-muted-foreground">{t("empty")}</p>
        ) : (
          <div className="flex flex-col gap-3">
            {question && (
              <p className="self-end bg-muted px-3 py-2 text-sm whitespace-pre-wrap pixel-frame">{question.content}</p>
            )}
            {question?.agent_run_id && !answer && (
              <p className="text-sm text-muted-foreground">
                {t("handedOff")}{" "}
                <a href={`/runs/${question.agent_run_id}`} className="text-sky underline-offset-2 hover:underline">
                  {t("openRun")}
                </a>
              </p>
            )}
            {answer &&
              (answer.content ? (
                <MarkdownBody text={answer.content} />
              ) : answer.status === "streaming" ? (
                <p className="text-sm text-muted-foreground">{t("thinking")}</p>
              ) : null)}
            {answer?.status === "failed" && <p className="text-sm text-destructive">{answer.error_message ?? t("failed")}</p>}
          </div>
        )}
      </section>
      {error ? (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(error).message}
        </p>
      ) : null}
      <form onSubmit={submit} className="flex items-end gap-2" data-testid="quick-form">
        <textarea
          ref={input}
          value={text}
          rows={2}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
          }}
          aria-label={t("label")}
          placeholder={t("placeholder")}
          className="min-h-10 min-w-0 flex-1 resize-none bg-card px-3 py-2 text-sm placeholder:text-muted-foreground pixel-frame pixel-sunken focus-visible:outline-none focus-visible:[--frame-color:var(--color-ring)]"
        />
        <Button type="submit" size="icon" aria-label={t("send")} disabled={!text.trim() || thread.isRunning || create.isPending}>
          <Send />
        </Button>
      </form>
    </>
  );
}

/** /quick's content: the shown chat, approvals, one input. */
export function QuickPanel({ className }: { className?: string }) {
  const t = useTranslations("quick");
  const chats = useQuery({ queryKey: chatKeys.list, queryFn: ({ signal }) => listChats(signal) });
  const newest = chats.data?.items[0]?.id ?? null;
  // The newest chat (the server orders them by the last message, so a chat moloko just wrote in
  // comes first), or none after "New chat" until its first question creates one.
  const [fresh, setFresh] = useState(false);
  const chatId = fresh ? null : newest;
  const first = useRef<string | null>(null);
  const takeFirst = useCallback(() => {
    const text = first.current;
    first.current = null;
    return text;
  }, []);

  // The window gets the keyboard (hotkey, tray): put the cursor in the input.
  const [focusKey, setFocusKey] = useState(0);
  useEffect(() => {
    const onFocus = () => setFocusKey((k) => k + 1);
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, []);

  return (
    <main className={cn("flex h-dvh flex-col gap-3 bg-background p-3 text-foreground", className)}>
      <header className="flex items-center gap-2">
        <h1 className="font-pixel text-lg">moloko</h1>
        <ConnectionDot />
        <span className="flex-1" />
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("newChat")}
          title={t("newChat")}
          onClick={() => {
            setFresh(true);
            setFocusKey((k) => k + 1);
          }}
        >
          <SquarePen />
        </Button>
        <a
          href={chatId ? `/chat/${chatId}` : "/chat"}
          className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
        >
          {t("openFull")} <ExternalLink className="size-3" />
        </a>
      </header>
      <QuickApprovals />
      <QuickChat
        key={chatId ?? "new"}
        chatId={chatId}
        focusKey={focusKey}
        takeFirst={takeFirst}
        onCreated={(text) => {
          first.current = text;
          setFresh(false);
        }}
      />
    </main>
  );
}
