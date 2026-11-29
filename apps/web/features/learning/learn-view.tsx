"use client";

import type { CardOut, TopicOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Plus, Sparkles, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { EmptyState } from "@/features/mascot/empty-state";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import {
  createTopic,
  deleteTopic,
  dueCards,
  getLearning,
  learningKeys,
  listTopics,
  reviewCard,
  setTeacher,
  topicCards,
  updateTopic,
} from "@/lib/api/learning";

const RATINGS = [1, 2, 3, 4] as const;

/** One due card: question first, the answer on tap, then how well it was remembered. */
function Review({ cards }: { cards: [CardOut, ...CardOut[]] }) {
  const t = useTranslations("learning");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [shown, setShown] = useState(false);
  const card = cards[0];
  const rate = useMutation({
    mutationFn: (rating: 1 | 2 | 3 | 4) => reviewCard(card.id, rating),
    onSuccess: () => {
      setShown(false);
      void queryClient.invalidateQueries({ queryKey: learningKeys.all });
    },
  });
  return (
    <div className="flex flex-col gap-3 bg-card p-4 pixel-frame" data-testid="review-card">
      <p className="text-xs text-muted-foreground">
        {card.topic_title} · {t("left", { count: cards.length })}
      </p>
      <p className="text-base font-medium whitespace-pre-wrap">{card.question}</p>
      {shown ? (
        <>
          <p className="border-t pt-3 text-sm whitespace-pre-wrap">{card.answer}</p>
          <div className="flex flex-wrap gap-2">
            {RATINGS.map((r) => (
              <Button
                key={r}
                variant={r === 3 ? "default" : "outline"}
                disabled={rate.isPending}
                onClick={() => rate.mutate(r)}
              >
                {t(`rating.${r}`)}
              </Button>
            ))}
          </div>
        </>
      ) : (
        <Button className="self-start" onClick={() => setShown(true)}>
          {t("showAnswer")}
        </Button>
      )}
      {rate.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(rate.error).message}
        </p>
      )}
    </div>
  );
}

function TopicItem({ topic }: { topic: TopicOut }) {
  const t = useTranslations("learning");
  const format = useFormatter();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const cards = useQuery({
    queryKey: learningKeys.cards(topic.id),
    queryFn: ({ signal }) => topicCards(topic.id, signal),
    enabled: open,
  });
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: learningKeys.all });
  const archive = useMutation({
    mutationFn: () => updateTopic(topic.id, { status: topic.status === "active" ? "archived" : "active" }),
    onSuccess: invalidate,
  });
  const remove = useMutation({ mutationFn: () => deleteTopic(topic.id), onSuccess: invalidate });
  return (
    <li className="flex flex-col gap-2 bg-card p-4 pixel-frame" data-topic={topic.title}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 font-medium">
            {topic.source === "chat" && <Sparkles className="size-3.5 shrink-0" aria-label={t("fromChat")} />}
            {topic.title}
          </p>
          <p className="text-xs text-muted-foreground">
            {t("cards", { count: topic.cards ?? 0 })} · {t("dueCount", { count: topic.due ?? 0 })} ·{" "}
            {format.dateTime(new Date(topic.created_at), { dateStyle: "medium" })}
          </p>
          {topic.notes && <p className="text-sm text-muted-foreground">{topic.notes}</p>}
        </div>
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
            {open ? t("hideCards") : t("showCards")}
          </Button>
          <Button size="sm" variant="ghost" disabled={archive.isPending} onClick={() => archive.mutate()}>
            {topic.status === "active" ? t("archive") : t("restore")}
          </Button>
          <Button
            size="icon"
            variant="ghost"
            aria-label={t("delete")}
            disabled={remove.isPending}
            onClick={async () => {
              if (await confirm({ title: t("deleteConfirm", { title: topic.title }), confirmLabel: t("delete"), destructive: true }))
                remove.mutate();
            }}
          >
            <Trash2 />
          </Button>
        </div>
      </div>
      {open && (
        <ul className="flex flex-col gap-2 border-l pl-3 text-sm">
          {cards.data?.map((c) => (
            <li key={c.id}>
              <p className="font-medium">{c.question}</p>
              <p className="text-muted-foreground">{c.answer}</p>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function AddTopic({ onDone }: { onDone: () => void }) {
  const t = useTranslations("learning");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const add = useMutation({
    mutationFn: () => createTopic({ title: title.trim(), notes: notes.trim() }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: learningKeys.all });
      onDone();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    if (title.trim()) add.mutate();
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 bg-card p-4 pixel-frame">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("topicTitle")}</Label>
        <Input id={`${uid}-title`} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} autoFocus />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-notes`}>{t("topicNotes")}</Label>
        <Input id={`${uid}-notes`} value={notes} maxLength={4000} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {add.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(add.error).message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={!title.trim() || add.isPending}>
          {add.isPending ? t("writingCards") : t("add")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

/** The Learning page (Sprint 16): today's reviews, then the topics. */
export function LearnView() {
  const t = useTranslations("learning");
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [archived, setArchived] = useState(false);
  const overview = useQuery({ queryKey: learningKeys.overview, queryFn: ({ signal }) => getLearning(signal) });
  const due = useQuery({ queryKey: learningKeys.due, queryFn: ({ signal }) => dueCards(signal) });
  const topics = useQuery({ queryKey: learningKeys.topics(archived), queryFn: ({ signal }) => listTopics(archived, signal) });
  const toggle = useMutation({
    mutationFn: (on: boolean) => setTeacher(on),
    onSuccess: (data) => queryClient.setQueryData(learningKeys.overview, data),
  });
  const o = overview.data;
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle>{t("todayTitle")}</CardTitle>
          <CardDescription>
            {o ? t("summary", { due: o.due, reviewed: o.reviewed_week, topics: o.topics }) : t("intro")}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {due.isPending && <LoadingState />}
          {due.isError && !due.data && <ErrorState error={due.error} onRetry={() => due.refetch()} />}
          {due.data && due.data.length > 0 && <Review cards={due.data as [CardOut, ...CardOut[]]} />}
          {due.data && due.data.length === 0 && <EmptyState title={t("nothingDue")} mood="sleep" className="border border-dashed" />}
          {o && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={o.enabled && o.available}
                disabled={!o.available || toggle.isPending}
                onChange={(e) => toggle.mutate(e.target.checked)}
              />
              {t("noticeTopics")}
            </label>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("topicsTitle")}</CardTitle>
          <CardDescription>{t("topicsDescription")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} />
              {t("showArchived")}
            </label>
            {!adding && (
              <Button onClick={() => setAdding(true)}>
                <Plus /> {t("addTopic")}
              </Button>
            )}
          </div>
          {adding && <AddTopic onDone={() => setAdding(false)} />}
          {topics.isPending && <LoadingState />}
          <ul className="flex flex-col gap-3">
            {topics.data?.map((topic) => (
              <TopicItem key={topic.id} topic={topic} />
            ))}
          </ul>
          {topics.data?.length === 0 && !adding && <p className="text-sm text-muted-foreground">{t("noTopics")}</p>}
        </CardContent>
      </Card>
    </div>
  );
}
