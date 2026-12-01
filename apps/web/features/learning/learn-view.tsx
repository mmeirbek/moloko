"use client";

import type { CardOut, StudySessionOut, StudyPreferencesOut, TodayOut, TopicOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useId, useState, type FormEvent } from "react";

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
  finishStudySession,
  getLearning,
  getStudyPreferences,
  getToday,
  learningKeys,
  listTopics,
  reviewCard,
  saveStudyPreferences,
  setTeacher,
  startStudySession,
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

function clock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

/** Streak, goal, the next useful action and the five-minute session. */
function TodayPanel({ today }: { today: TodayOut }) {
  const t = useTranslations("learning");
  const format = useFormatter();
  const queryClient = useQueryClient();
  const toMessage = useErrorMessage();
  const [now, setNow] = useState(() => Date.now());
  const session = today.session;
  useEffect(() => {
    if (!session) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [session]);
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: learningKeys.all });
  const start = useMutation({
    mutationFn: () => startStudySession(today.comeback.needed ? "comeback" : "review"),
    onSuccess: invalidate,
  });
  const finish = useMutation({
    mutationFn: (open: StudySessionOut) => finishStudySession(open.id),
    onSuccess: invalidate,
  });
  const elapsed = session ? Math.max(0, Math.floor((now - Date.parse(session.started_at)) / 1000)) : 0;
  const next =
    today.next_action === "comeback"
      ? t("nextComeback")
      : today.next_action === "review"
        ? t("nextReview", { due: today.due })
        : today.next_action === "done"
          ? t("nextDone")
          : t("nextSession");
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        <p data-testid="streak">
          <span className="font-medium">{t("streak", { current: today.streak.current })}</span>{" "}
          <span className="text-muted-foreground">
            {t("streakBest", { longest: today.streak.longest })} ·{" "}
            {t("freezes", { count: today.streak.freezes })}
          </span>
        </p>
        <p className="text-muted-foreground" data-testid="goal">
          {t("goal", {
            minutes: today.goal.minutes_today,
            goal: today.goal.daily_minutes,
            days: today.goal.days_studied,
            week: today.goal.weekly_days,
          })}
        </p>
      </div>
      <ol className="flex gap-1.5" aria-label={t("weekLabel")}>
        {today.goal.week.map((day) => (
          <li
            key={day.date}
            title={t("weekDay", { day: day.date, minutes: day.minutes })}
            className={`flex size-8 flex-col items-center justify-center border text-[10px] ${
              day.studied ? "border-primary bg-primary/20" : "border-dashed text-muted-foreground"
            }`}
          >
            <span aria-hidden>{format.dateTime(new Date(`${day.date}T12:00:00`), { weekday: "narrow" })}</span>
            <span className="sr-only">{t("weekDay", { day: day.date, minutes: day.minutes })}</span>
          </li>
        ))}
      </ol>
      <p className="text-sm">{next}</p>
      {today.comeback.needed && (
        <p className="border-l-2 border-primary pl-3 text-sm">
          {t("comeback", { days: today.comeback.missed_days })}
        </p>
      )}
      {session ? (
        <div className="flex flex-wrap items-center gap-2 bg-primary/10 p-3 text-sm" data-testid="study-session">
          <span className="font-medium">{t("sessionRunning", { time: clock(elapsed) })}</span>
          <Button size="sm" disabled={finish.isPending} onClick={() => finish.mutate(session)}>
            {t("finishSession")}
          </Button>
        </div>
      ) : (
        <Button className="self-start" variant={today.comeback.needed ? "default" : "outline"} disabled={start.isPending} onClick={() => start.mutate()}>
          {today.comeback.needed ? t("startComeback") : t("startSession")}
        </Button>
      )}
      {start.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(start.error).message}
        </p>
      )}
      {finish.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(finish.error).message}
        </p>
      )}
    </div>
  );
}

/** Time, goals and quiet hours. The browser's time zone is used when the owner saves. */
function ReminderSettings() {
  const prefs = useQuery({ queryKey: learningKeys.preferences, queryFn: ({ signal }) => getStudyPreferences(signal) });
  if (prefs.isError) return <ErrorState error={prefs.error} onRetry={() => prefs.refetch()} />;
  if (!prefs.data) return <LoadingState />;
  return <ReminderForm prefs={prefs.data} />;
}

function ReminderForm({ prefs }: { prefs: StudyPreferencesOut }) {
  const t = useTranslations("learning");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [form, setForm] = useState<StudyPreferencesOut>(prefs);
  const save = useMutation({
    mutationFn: (value: StudyPreferencesOut) =>
      saveStudyPreferences({
        daily_goal_minutes: value.daily_goal_minutes,
        weekly_goal_days: value.weekly_goal_days,
        reminder_time: value.reminder_time,
        timezone: value.timezone,
        quiet_start: value.quiet_start,
        quiet_end: value.quiet_end,
        reminders_enabled: value.reminders_enabled,
        comeback_enabled: value.comeback_enabled,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(learningKeys.preferences, data);
      void queryClient.invalidateQueries({ queryKey: learningKeys.all });
    },
  });
  const update = (patch: Partial<StudyPreferencesOut>) => setForm({ ...form, ...patch });
  const detect = () => {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (zone) update({ timezone: zone });
  };
  return (
    <form
      className="flex flex-col gap-3 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(form);
      }}
    >
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={form.reminders_enabled}
          onChange={(e) => update({ reminders_enabled: e.target.checked })}
        />
        {t("reminderOn")}
      </label>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-time`}>{t("reminderTime")}</Label>
          <Input
            id={`${uid}-time`}
            type="time"
            value={form.reminder_time}
            onChange={(e) => update({ reminder_time: e.target.value })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-daily`}>{t("dailyGoal")}</Label>
          <Input
            id={`${uid}-daily`}
            type="number"
            min={5}
            max={240}
            value={form.daily_goal_minutes}
            onChange={(e) => update({ daily_goal_minutes: Number(e.target.value) })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-weekly`}>{t("weeklyGoal")}</Label>
          <Input
            id={`${uid}-weekly`}
            type="number"
            min={1}
            max={7}
            value={form.weekly_goal_days}
            onChange={(e) => update({ weekly_goal_days: Number(e.target.value) })}
          />
        </div>
      </div>
      <p className="text-muted-foreground">
        {t("quietHours", { start: form.quiet_start, end: form.quiet_end })} · {t("timezone", { zone: form.timezone })}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={save.isPending}>
          {t("saveReminder")}
        </Button>
        <Button type="button" variant="ghost" onClick={detect}>
          {t("detectTimezone")}
        </Button>
      </div>
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
    </form>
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

/** The Learning page (Sprint 16): today's reviews, then the topics. Sprint 19 adds the
 *  streak, goals, focus sessions and the one reminder a day. */
export function LearnView() {
  const t = useTranslations("learning");
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [archived, setArchived] = useState(false);
  const overview = useQuery({ queryKey: learningKeys.overview, queryFn: ({ signal }) => getLearning(signal) });
  const today = useQuery({ queryKey: learningKeys.today, queryFn: ({ signal }) => getToday(signal) });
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
          {today.isPending && <LoadingState />}
          {today.isError && !today.data && <ErrorState error={today.error} onRetry={() => today.refetch()} />}
          {today.data && <TodayPanel today={today.data} />}
          {today.data && today.data.cards.length > 0 && <Review cards={today.data.cards as [CardOut, ...CardOut[]]} />}
          {today.data && today.data.cards.length === 0 && (
            <EmptyState title={t("nothingDue")} mood="sleep" className="border border-dashed" />
          )}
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
          <CardTitle>{t("reminderTitle")}</CardTitle>
          <CardDescription>{t("reminderDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <ReminderSettings />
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
