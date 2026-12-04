"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { ArrowLeft, ChevronLeft, ChevronRight, Eye, MessageSquare, RotateCcw } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { coachKeys, setLessonProgress, streamAsk } from "@/lib/api/chess-coach";

import { InteractiveBoard, type BoardMove } from "./interactive-board";
import { answerArrows, arrowsOf, boardAt, solves, type Lesson } from "./lesson-engine";
import { TeacherBubble, TeacherLayout } from "./teacher-ui";
import { useCoachStream } from "./use-coach-stream";

/** One lesson on the board, step by step; progress is saved as you go. */
export function LessonPlayer({
  lesson,
  title,
  startAt,
  onClose,
}: {
  lesson: Lesson;
  title: string;
  startAt: number;
  onClose: () => void;
}) {
  const t = useTranslations("chess.teacher.lessons");
  const queryClient = useQueryClient();
  const [index, setIndex] = useState(Math.min(startAt, lesson.steps.length - 1));
  const [solved, setSolved] = useState(false);
  const [tries, setTries] = useState(0);
  const [reveal, setReveal] = useState(false);
  const [wrong, setWrong] = useState<BoardMove | null>(null);
  const { answer, run, clear } = useCoachStream();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const save = useMutation({
    mutationFn: ({ step, done }: { step: number; done: boolean }) => setLessonProgress(lesson.id, step, done),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: coachKeys.progress }),
  });

  const step = lesson.steps[index] ?? lesson.steps[0]!;
  const board = boardAt(lesson, index, solved);
  const isTask = step.kind === "task";
  const last = index === lesson.steps.length - 1;
  const canGoOn = !isTask || solved;

  function go(next: number) {
    setIndex(next);
    setSolved(false);
    setTries(0);
    setReveal(false);
    setWrong(null);
    clear();
    const done = next >= lesson.steps.length - 1 && lesson.steps[next]?.kind !== "task";
    save.mutate({ step: next, done });
  }

  function onMove(m: BoardMove) {
    if (step.kind !== "task") return;
    if (solves(step, m.san)) {
      setSolved(true);
      setWrong(null);
      if (last) save.mutate({ step: index, done: true });
      return;
    }
    setTries((n) => n + 1);
    setWrong(m);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setWrong(null), 700); // show the try, then put it back
  }

  const arrows =
    answer.facts?.fen === board.fen && answer.facts.arrows
      ? answer.facts.arrows
      : isTask && !solved
        ? reveal
          ? answerArrows(board.fen, step)
          : []
        : arrowsOf(step.arrows);
  const text = step.kind === "task" ? (solved ? step.success : step.text) : step.text;

  return (
    <div className="flex flex-col gap-3" data-testid="lesson-player">
      <div className="flex items-center gap-2">
        <Button size="sm" variant="ghost" onClick={onClose}>
          <ArrowLeft /> {t("back")}
        </Button>
        <h2 className="min-w-0 flex-1 truncate text-base font-semibold">{title}</h2>
        <span className="text-xs text-muted-foreground">{t("stepOf", { step: index + 1, total: lesson.steps.length })}</span>
      </div>
      <TeacherLayout
        board={
          <InteractiveBoard
            fen={wrong?.fen ?? board.fen}
            orientation={board.orientation}
            movable={isTask && !solved && !wrong ? "turn" : "none"}
            onMove={onMove}
            arrows={wrong ? [] : arrows}
            marks={isTask && !solved ? [] : (step.marks ?? [])}
            lastMove={wrong ? { from: wrong.from, to: wrong.to } : board.lastMove}
            testId="lesson-board"
          />
        }
        panel={
          <>
            <TeacherBubble sentences={text ? [text] : []} testId="lesson-text">
              {isTask && !solved && (
                <p className="text-sm font-medium text-primary">{t("yourMove")}</p>
              )}
              {isTask && !solved && tries > 0 && (
                <p className="text-sm text-orange-700 dark:text-orange-400" data-testid="lesson-hint">
                  {t("notThat")} {step.hint}
                </p>
              )}
            </TeacherBubble>
            {(answer.streaming || answer.sentences.length > 0 || answer.error != null) && (
              <TeacherBubble title={t("askedTitle")} sentences={answer.sentences} streaming={answer.streaming} done={answer.done} error={answer.error} />
            )}
            <div className="flex flex-wrap gap-1.5">
              <Button size="sm" variant="outline" disabled={index === 0} onClick={() => go(index - 1)} aria-label={t("previous")}>
                <ChevronLeft />
              </Button>
              {!last ? (
                <Button size="sm" onClick={() => go(index + 1)} disabled={!canGoOn} data-testid="lesson-next">
                  {t("next")} <ChevronRight />
                </Button>
              ) : (
                <Button size="sm" onClick={onClose} disabled={!canGoOn} data-testid="lesson-finish">
                  {t("finish")}
                </Button>
              )}
              {isTask && !solved && (
                <Button size="sm" variant="outline" onClick={() => setReveal(true)} disabled={reveal}>
                  <Eye /> {t("show")}
                </Button>
              )}
              {isTask && !solved && tries > 0 && !last && (
                <Button size="sm" variant="ghost" onClick={() => go(index + 1)}>
                  {t("skip")}
                </Button>
              )}
              <Button
                size="sm"
                variant="outline"
                onClick={() =>
                  void run(`lesson-${board.fen}`, (h, s) => streamAsk({ fen: board.fen, question: t("askQuestion", { title }) }, h, s))
                }
                disabled={answer.streaming}
              >
                <MessageSquare /> {t("ask")}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => go(0)} aria-label={t("restart")}>
                <RotateCcw />
              </Button>
            </div>
          </>
        }
      />
    </div>
  );
}
