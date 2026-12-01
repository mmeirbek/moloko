"use client";

import type { CardOut, ProjectOut, StudySessionOut, StudyPreferencesOut, TodayOut, TopicOut, WeekOut } from "@moloko/shared-types";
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
import { ApiError } from "@/lib/api/errors";
import {
  addMilestone,
  createProject,
  createTopic,
  deleteMilestone,
  deleteProject,
  deleteTopic,
  finishStudySession,
  getLearning,
  getProjects,
  getStudyPreferences,
  getToday,
  getWeek,
  learningKeys,
  listTopics,
  logProjectWork,
  reviewCard,
  saveStudyPreferences,
  saveWeeklyPlan,
  setMilestoneDone,
  setTeacher,
  shipProject,
  startStudySession,
  topicCards,
  updateProject,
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
        : today.next_action === "project"
          ? today.project?.overdue
            ? t("nextProjectOverdue", { title: today.project.milestone_title })
            : t("nextProject", { title: today.project?.milestone_title ?? "" })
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
        {today.week_focus && (
          <p className="text-muted-foreground" data-testid="week-focus">
            {t("focusThisWeek", { focus: today.week_focus })}
          </p>
        )}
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

const selectClass = "h-10 bg-background px-2 text-sm pixel-frame pixel-sunken";
const textareaClass = "bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken";

/** The Monday of this week (or another week) in the browser's zone, as a date-only string.
 *  The server normalizes any day to its Monday, so this only needs to be close. */
function mondayOf(offsetWeeks = 0): string {
  const date = new Date();
  date.setHours(12, 0, 0, 0);
  date.setDate(date.getDate() - ((date.getDay() + 6) % 7) + offsetWeeks * 7);
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

/** The project loop (Sprint 21): one real thing to ship, its steps and the time spent on it. */
function ProjectCard({ project }: { project: ProjectOut }) {
  const t = useTranslations("learning");
  const format = useFormatter();
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [title, setTitle] = useState("");
  const [when, setWhen] = useState("this");
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: learningKeys.all });
  const toggle = useMutation({
    mutationFn: ({ id, done }: { id: string; done: boolean }) =>
      setMilestoneDone(project.id, id, done),
    onSuccess: invalidate,
  });
  const removeStep = useMutation({
    mutationFn: (id: string) => deleteMilestone(project.id, id),
    onSuccess: invalidate,
  });
  const add = useMutation({
    mutationFn: () =>
      addMilestone(project.id, {
        title: title.trim(),
        week_start: when === "later" ? null : mondayOf(when === "next" ? 1 : 0),
      }),
    onSuccess: () => {
      setTitle("");
      invalidate();
    },
  });
  const work = useMutation({
    mutationFn: (minutes: number) => logProjectWork(project.id, minutes),
    onSuccess: invalidate,
  });
  const status = useMutation({
    mutationFn: (next: "active" | "paused") => updateProject(project.id, { status: next }),
    onSuccess: invalidate,
  });
  const ship = useMutation({ mutationFn: () => shipProject(project.id), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: () => deleteProject(project.id), onSuccess: invalidate });
  const shipped = project.status === "shipped";
  const paused = project.status === "paused";
  const statusLabel = shipped ? t("projectShipped") : paused ? t("projectPaused") : t("projectActive");
  const deadline =
    project.deadline === null
      ? t("projectNoDate")
      : project.days_left === null
        ? ""
        : project.days_left >= 0
          ? t("projectDeadlineLeft", { count: project.days_left })
          : t("projectOverdue");
  const focused = project.focus_milestone;
  const busy = work.isPending || toggle.isPending || status.isPending || ship.isPending;
  return (
    <article className="flex flex-col gap-3 bg-card p-4 pixel-frame" data-testid="project-card">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2 font-medium">
            {project.title}
            <span
              className={`border px-1.5 py-0.5 text-[10px] uppercase ${
                shipped ? "text-muted-foreground" : paused ? "text-muted-foreground" : "border-primary text-primary"
              }`}
            >
              {statusLabel}
            </span>
          </p>
          {project.goal && <p className="text-sm text-muted-foreground">{project.goal}</p>}
          <p className="text-xs text-muted-foreground">
            {project.total > 0 ? t("projectProgress", { done: project.done, total: project.total }) : t("projectNoMilestones")}
            {" · "}
            {deadline}
            {project.deadline && project.days_left !== null && project.days_left >= 0
              ? ` · ${format.dateTime(new Date(`${project.deadline}T12:00:00`), { day: "numeric", month: "short" })}`
              : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          {!shipped && (
            <Button
              size="sm"
              variant="ghost"
              disabled={status.isPending}
              onClick={() => status.mutate(paused ? "active" : "paused")}
            >
              {paused ? t("projectResume") : t("projectPause")}
            </Button>
          )}
          {!shipped && (
            <Button
              size="sm"
              variant="outline"
              disabled={ship.isPending}
              onClick={async () => {
                if (await confirm({ title: t("projectShipConfirm", { title: project.title }), confirmLabel: t("projectShip") }))
                  ship.mutate();
              }}
            >
              {t("projectShip")}
            </Button>
          )}
          <Button
            size="icon"
            variant="ghost"
            aria-label={t("projectDelete")}
            disabled={remove.isPending}
            onClick={async () => {
              if (
                await confirm({
                  title: t("projectDeleteConfirm", { title: project.title }),
                  confirmLabel: t("projectDelete"),
                  destructive: true,
                })
              )
                remove.mutate();
            }}
          >
            <Trash2 />
          </Button>
        </div>
      </div>
      {focused && !shipped && (
        <p className="border-l-2 border-primary pl-3 text-sm">
          {project.focus_is_overdue
            ? t("projectOverdueStep", { title: focused.title })
            : t("projectThisWeekStep", { title: focused.title })}
        </p>
      )}
      {project.milestones.length > 0 && (
        <ul className="flex flex-col gap-1.5">
          {project.milestones.map((step) => {
            const done = step.done_at !== null;
            return (
              <li key={step.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={done}
                  disabled={shipped || toggle.isPending}
                  aria-label={step.title}
                  onChange={(e) => toggle.mutate({ id: step.id, done: e.target.checked })}
                />
                <span className={`min-w-0 flex-1 ${done ? "text-muted-foreground line-through" : ""}`}>
                  {step.title}
                </span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {step.week_start
                    ? format.dateTime(new Date(`${step.week_start}T12:00:00`), { day: "numeric", month: "short" })
                    : t("projectLater")}
                </span>
                {!shipped && (
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label={t("projectDelete")}
                    disabled={removeStep.isPending}
                    onClick={() => removeStep.mutate(step.id)}
                  >
                    <Trash2 />
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {!shipped && (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (title.trim()) add.mutate();
          }}
        >
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <Label htmlFor={`${uid}-step`}>{t("projectAddMilestone")}</Label>
            <Input
              id={`${uid}-step`}
              value={title}
              maxLength={200}
              placeholder={t("projectMilestonePlaceholder")}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={`${uid}-when`}>{t("projectWhen")}</Label>
            <select id={`${uid}-when`} value={when} onChange={(e) => setWhen(e.target.value)} className={selectClass}>
              <option value="this">{t("projectThisWeek")}</option>
              <option value="next">{t("projectNextWeek")}</option>
              <option value="later">{t("projectLater")}</option>
            </select>
          </div>
          <Button type="submit" variant="outline" disabled={!title.trim() || add.isPending}>
            <Plus /> {t("projectAddMilestone")}
          </Button>
        </form>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {!shipped && (
          <span className="text-xs text-muted-foreground">{t("projectLogWork")}</span>
        )}
        {!shipped &&
          [5, 15, 25, 45].map((minutes) => (
            <Button
              key={minutes}
              size="sm"
              variant="outline"
              disabled={busy || paused}
              onClick={() => work.mutate(minutes)}
            >
              {t("projectLogMinutes", { minutes })}
            </Button>
          ))}
        {project.minutes_total > 0 && (
          <span className="text-xs text-muted-foreground">
            {t("projectWorked", { minutes: project.minutes_week, total: project.minutes_total })}
          </span>
        )}
        {shipped && project.shipped_at && (
          <span className="text-xs text-muted-foreground">
            {t("projectShippedOn", {
              date: format.dateTime(new Date(project.shipped_at), { dateStyle: "medium" }),
            })}
          </span>
        )}
      </div>
      {(toggle.error || removeStep.error || add.error || work.error || status.error || ship.error || remove.error) && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(toggle.error ?? removeStep.error ?? add.error ?? work.error ?? status.error ?? ship.error ?? remove.error).message}
        </p>
      )}
    </article>
  );
}

function ProjectForm({ onDone }: { onDone: () => void }) {
  const t = useTranslations("learning");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [title, setTitle] = useState("");
  const [goal, setGoal] = useState("");
  const [deadline, setDeadline] = useState("");
  const create = useMutation({
    mutationFn: () =>
      createProject({ title: title.trim(), goal: goal.trim(), deadline: deadline || null }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: learningKeys.all });
      onDone();
    },
  });
  return (
    <form
      className="flex flex-col gap-3 bg-card p-4 pixel-frame"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim()) create.mutate();
      }}
    >
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-title`}>{t("projectName")}</Label>
        <Input
          id={`${uid}-title`}
          value={title}
          maxLength={160}
          placeholder={t("projectNamePlaceholder")}
          onChange={(e) => setTitle(e.target.value)}
          autoFocus
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-goal`}>{t("projectGoal")}</Label>
        <textarea
          id={`${uid}-goal`}
          value={goal}
          maxLength={4000}
          rows={2}
          placeholder={t("projectGoalPlaceholder")}
          onChange={(e) => setGoal(e.target.value)}
          className={textareaClass}
        />
      </div>
      <div className="flex flex-col gap-1.5 sm:w-56">
        <Label htmlFor={`${uid}-deadline`}>{t("projectDeadline")}</Label>
        <Input
          id={`${uid}-deadline`}
          type="date"
          value={deadline}
          onChange={(e) => setDeadline(e.target.value)}
        />
      </div>
      {create.error && (
        <p role="alert" className="text-sm text-destructive">
          {create.error instanceof ApiError && create.error.code === "conflict"
            ? t("projectLimit")
            : toMessage(create.error).message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={!title.trim() || create.isPending}>
          {t("projectCreate")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

function ProjectsPanel() {
  const t = useTranslations("learning");
  const [starting, setStarting] = useState(false);
  const projects = useQuery({ queryKey: learningKeys.projects, queryFn: ({ signal }) => getProjects(signal) });
  return (
    <Card id="project" className="scroll-mt-20">
      <CardHeader>
        <CardTitle>{t("projectTitle")}</CardTitle>
        <CardDescription>{t("projectDescription")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {projects.isPending && <LoadingState />}
        {projects.isError && !projects.data && (
          <ErrorState error={projects.error} onRetry={() => projects.refetch()} />
        )}
        {projects.data?.map((project) => <ProjectCard key={project.id} project={project} />)}
        {projects.data?.length === 0 && !starting && (
          <div className="flex flex-col items-start gap-3">
            <EmptyState title={t("projectEmpty")} mood="idle" className="w-full border border-dashed" />
            <Button onClick={() => setStarting(true)}>
              <Plus /> {t("projectNew")}
            </Button>
          </div>
        )}
        {starting && <ProjectForm onDone={() => setStarting(false)} />}
        {!starting && (projects.data?.length ?? 0) > 0 && (
          <Button className="self-start" variant="outline" onClick={() => setStarting(true)}>
            <Plus /> {t("projectStartAnother")}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

/** The review form: how many days to study next week and what to focus on. The fields start
 *  from the saved plan, or from the suggestion when there is none. */
function WeekPlanForm({ week, topics }: { week: WeekOut; topics: TopicOut[] }) {
  const t = useTranslations("learning");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [goalDays, setGoalDays] = useState(week.next_plan?.goal_days ?? week.goal_days);
  const [focus, setFocus] = useState(week.next_plan?.focus_topic_id ?? week.suggestion?.topic_id ?? "");
  const [note, setNote] = useState(week.next_plan?.focus_note ?? "");
  // A saved plan may point at a topic that was not reviewed this week, so it is not in the
  // list yet; keep it in the select instead of silently showing an empty choice.
  const options = topics.map((topic) => ({ id: topic.id, title: topic.title }));
  const planned = week.next_plan;
  if (planned?.focus_topic_id && !options.some((topic) => topic.id === planned.focus_topic_id)) {
    options.push({ id: planned.focus_topic_id, title: planned.focus_title || t("weekFocus") });
  }
  const save = useMutation({
    mutationFn: () =>
      saveWeeklyPlan({
        week_start: week.week_start,
        goal_days: goalDays,
        focus_topic_id: focus || null,
        focus_note: note,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: learningKeys.all });
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 bg-card p-4 pixel-frame" data-testid="week-plan">
      <p className="text-sm font-medium">{t("weekReviewTitle")}</p>
      <p className="text-xs text-muted-foreground">{t("weekReviewHint")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-goal`}>{t("weekGoalDays")}</Label>
          <select
            id={`${uid}-goal`}
            value={goalDays}
            onChange={(e) => setGoalDays(Number(e.target.value))}
            className={selectClass}
          >
            {[1, 2, 3, 4, 5, 6, 7].map((days) => (
              <option key={days} value={days}>
                {days}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-focus`}>{t("weekFocus")}</Label>
          <select
            id={`${uid}-focus`}
            value={focus}
            onChange={(e) => setFocus(e.target.value)}
            className={selectClass}
          >
            <option value="">{t("weekNoFocus")}</option>
            {options.map((topic) => (
              <option key={topic.id} value={topic.id}>
                {topic.title}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-note`}>{t("weekNote")}</Label>
        <textarea
          id={`${uid}-note`}
          value={note}
          maxLength={280}
          rows={2}
          onChange={(e) => setNote(e.target.value)}
          className={textareaClass}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={save.isPending}>
          {t("weekSave")}
        </Button>
        {week.suggestion && (
          <span className="text-xs text-muted-foreground">
            {t("weekSuggestion", { title: week.suggestion.title })}
          </span>
        )}
        {week.next_plan && (
          <span className="text-xs text-muted-foreground">
            {t("weekReviewed", {
              date: format.dateTime(new Date(week.next_plan.reviewed_at), {
                day: "numeric",
                month: "short",
              }),
            })}
          </span>
        )}
        {save.isSuccess && <span className="text-xs text-primary">{t("weekSaved")}</span>}
      </div>
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
    </form>
  );
}

function WeekBody({ week, topics }: { week: WeekOut; topics: TopicOut[] }) {
  const t = useTranslations("learning");
  const format = useFormatter();
  const left = Math.max(0, week.goal_days - week.days_studied);
  const focus = (plan: WeekOut["next_plan"]) => plan?.focus_title || plan?.focus_note || "";
  const day = (date: string) =>
    format.dateTime(new Date(`${date}T12:00:00`), { day: "numeric", month: "short" });
  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        <span className="font-medium" data-testid="week-days">
          {t("weekDays", { days: week.days_studied, goal: week.goal_days })}
        </span>
        <span className="text-muted-foreground">{t("weekMinutes", { minutes: week.minutes })}</span>
        <span className="text-muted-foreground">{t("weekReviews", { count: week.reviews })}</span>
        {week.project_minutes > 0 && (
          <span className="text-muted-foreground">
            {t("weekProject", { minutes: week.project_minutes })}
          </span>
        )}
        {week.best_day && (
          <span className="text-muted-foreground">
            {t("weekBest", { date: day(week.best_day), minutes: week.best_day_minutes })}
          </span>
        )}
      </div>
      <p className="text-sm">{week.goal_met ? t("weekGoalMet") : t("weekGoalLeft", { count: left })}</p>
      {week.topics.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-xs text-muted-foreground">{t("weekTopics")}</p>
          <ul className="flex flex-wrap gap-2">
            {week.topics.map((topic) => (
              <li key={topic.id} className="border px-2 py-1 text-xs">
                {topic.title} · {t("weekReviews", { count: topic.reviews })}
                {topic.due > 0 ? ` · ${t("weekTopicDue", { count: topic.due })}` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
      {week.plan ? (
        <p className="border-l-2 border-primary pl-3 text-sm">
          <span className="font-medium">{t("weekPlan")}</span> ·{" "}
          {t("weekPlanGoal", { goal: week.plan.goal_days })}
          {focus(week.plan) ? ` · ${t("weekPlanFocus", { focus: focus(week.plan) })}` : ""}
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">{t("weekNoPlan")}</p>
      )}
      {week.next_plan && (
        <p className="border-l-2 border-primary pl-3 text-sm">
          <span className="font-medium">{t("weekNextPlan")}</span> ·{" "}
          {t("weekPlanGoal", { goal: week.next_plan.goal_days })}
          {focus(week.next_plan) ? ` · ${t("weekPlanFocus", { focus: focus(week.next_plan) })}` : ""}
        </p>
      )}
      <WeekPlanForm week={week} topics={topics} />
    </>
  );
}

/** The weekly loop (Sprint 20): this week's numbers, the plan for it, and the review that
 *  sets the next week's goal and focus. */
function WeekPanel({ topics }: { topics: TopicOut[] }) {
  const t = useTranslations("learning");
  const week = useQuery({ queryKey: learningKeys.weekly, queryFn: ({ signal }) => getWeek(signal) });
  return (
    <Card id="week" className="scroll-mt-20">
      <CardHeader>
        <CardTitle>{t("weekTitle")}</CardTitle>
        <CardDescription>{t("weekDescription")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {week.isPending && <LoadingState />}
        {week.isError && !week.data && <ErrorState error={week.error} onRetry={() => week.refetch()} />}
        {week.data && <WeekBody week={week.data} topics={topics} />}
      </CardContent>
    </Card>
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
 *  streak, goals, focus sessions and the one reminder a day; Sprint 20 adds the weekly
 *  review that sets next week's goal and focus. */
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
      <ProjectsPanel />
      <WeekPanel topics={topics.data ?? []} />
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
