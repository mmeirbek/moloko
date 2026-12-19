"use client";

import type { FeedbackResult, MessageOut, MessagePage } from "@moloko/shared-types";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { ThumbsDown, ThumbsUp, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { chatKeys } from "@/lib/api/chat";
import { clearFeedback, helpKeys, setFeedback } from "@/lib/api/help";
import { cn } from "@/lib/utils";

import { nextRating, outcome, reasonsFor, toggleReason, type Rating, type Reason } from "./feedback";

type Notice = { kind: ReturnType<typeof outcome>; text?: string } | null;

/**
 * 👍/👎 under an answer (memory v3). A tap saves the rating at once; after it a small row of
 * reason chips and an optional note opens — a note that states a rule ("пиши короче") becomes
 * a rule moloko follows, chips are evidence. The same thumb again takes the rating back.
 * Returns the two buttons (for the action bar) and the panel (below it).
 */
export function useAnswerFeedback(message: MessageOut) {
  const t = useTranslations("chat.feedback");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const rating = (message.feedback?.rating ?? null) as Rating | null;
  const [open, setOpen] = useState(false);
  const [reasons, setReasons] = useState<Reason[]>([]);
  const [note, setNote] = useState("");
  const [notice, setNotice] = useState<Notice>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  function patch(feedback: MessageOut["feedback"]) {
    queryClient.setQueryData<MessagePage>(chatKeys.messages(message.conversation_id), (page) =>
      page ? { ...page, items: page.items.map((m) => (m.id === message.id ? { ...m, feedback } : m)) } : page,
    );
  }

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  function tap(tapped: Rating) {
    const next = nextRating(rating, tapped);
    setNotice(null);
    setReasons([]);
    setNote("");
    void run(async () => {
      if (next === null) {
        await clearFeedback(message.id);
        patch(null);
        setOpen(false);
        return;
      }
      await setFeedback(message.id, { rating: next, reasons: [] });
      patch({ rating: next, reasons: [], note: null });
      setOpen(true);
    });
  }

  function save(e: FormEvent) {
    e.preventDefault();
    if (rating === null) return;
    const text = note.trim();
    void run(async () => {
      const result: FeedbackResult = await setFeedback(message.id, {
        rating,
        reasons,
        note: text || null,
      });
      patch({ rating, reasons, note: text || null });
      const kind = outcome(result);
      setNotice({ kind, text: result.preference?.text ?? result.proposed?.[0]?.text });
      setOpen(false);
      if (kind === "rule" || kind === "proposed") void queryClient.invalidateQueries({ queryKey: helpKeys.all });
    });
  }

  const thumb = (value: Rating) => {
    const Icon = value === 1 ? ThumbsUp : ThumbsDown;
    const label = value === 1 ? t("good") : t("bad");
    const pressed = rating === value;
    return (
      <Button
        key={value}
        variant="ghost"
        size="icon"
        className={cn("size-8 text-muted-foreground", pressed && "text-foreground")}
        aria-label={pressed ? t("undo") : label}
        title={pressed ? t("undo") : label}
        aria-pressed={pressed}
        disabled={busy}
        onClick={() => tap(value)}
        data-testid={value === 1 ? "feedback-good" : "feedback-bad"}
      >
        <Icon className={cn(pressed && "fill-current")} />
      </Button>
    );
  };

  const buttons = (
    <>
      {thumb(1)}
      {thumb(-1)}
    </>
  );

  const panel = (
    <>
      {open && rating !== null && (
        <form onSubmit={save} className="flex flex-col gap-2 bg-surface p-3 text-sm pixel-frame" data-testid="feedback-panel">
          <div className="flex items-center justify-between gap-2">
            <p id={`${uid}-reasons`} className="text-xs text-muted-foreground">
              {rating === 1 ? t("whatGood") : t("whatBad")}
            </p>
            <Button type="button" variant="ghost" size="icon" className="size-7" aria-label={t("close")} onClick={() => setOpen(false)}>
              <X />
            </Button>
          </div>
          <div role="group" aria-labelledby={`${uid}-reasons`} className="flex flex-wrap gap-1.5">
            {reasonsFor(rating).map((r) => {
              const on = reasons.includes(r);
              return (
                <Button
                  key={r}
                  type="button"
                  size="sm"
                  variant={on ? "default" : "outline"}
                  className="h-8 rounded-full px-3 text-xs"
                  aria-pressed={on}
                  onClick={() => setReasons((rs) => toggleReason(rs, r))}
                >
                  {t(`reasons.${r}`)}
                </Button>
              );
            })}
          </div>
          <label htmlFor={`${uid}-note`} className="sr-only">
            {t("notePlaceholder")}
          </label>
          <div className="flex gap-2">
            <Input
              id={`${uid}-note`}
              value={note}
              maxLength={300}
              onChange={(e) => setNote(e.target.value)}
              placeholder={t("notePlaceholder")}
              className="h-9 min-w-0 flex-1 text-base md:text-sm"
            />
            <Button type="submit" size="sm" className="h-9" disabled={busy || (reasons.length === 0 && !note.trim())}>
              {t("save")}
            </Button>
          </div>
        </form>
      )}
      {notice && (
        <p className="text-xs text-muted-foreground" role="status" data-testid="feedback-notice">
          {notice.kind === "rule" && t("rule", { text: notice.text ?? "" })}
          {notice.kind === "proposed" && t("proposed", { text: notice.text ?? "" })}
          {notice.kind === "rejected" && t("rejected")}
          {notice.kind === "saved" && t("saved")}{" "}
          {notice.kind !== "saved" && (
            <Link href="/settings/memory#help" className="underline">
              {t("settingsLink")}
            </Link>
          )}
        </p>
      )}
      {error !== null && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </>
  );

  return { buttons, panel };
}
