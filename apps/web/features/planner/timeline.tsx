"use client";

import type { PlannerAgentRun, PlannerBlock } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

import { Bot, Check, Plus, Repeat } from "@/components/icons";
import { cn } from "@/lib/utils";

import { CATEGORIES } from "./categories";
import { clampStart, durationParts, hm, pillHeight, showsEnd, snap, STEP, timelineRows } from "./time";

const PX_PER_STEP = 14; // dragging a pill by 14 px moves the block by 15 minutes

export function useDuration() {
  const t = useTranslations("planner");
  return (min: number) => {
    const { h, m } = durationParts(min);
    if (h && m) return t("durHM", { h, m });
    return h ? t("durH", { h }) : t("durM", { m });
  };
}

function Connector({ dashed }: { dashed?: boolean }) {
  return (
    <span
      aria-hidden
      className={cn(
        "absolute top-0 bottom-0 left-1/2 -translate-x-1/2",
        dashed ? "border-l border-dashed border-border" : "w-0.5 rounded-full bg-border",
      )}
    />
  );
}

function BlockRow({
  block,
  current,
  showEnd,
  onOpen,
  onMove,
  onToggle,
}: {
  block: PlannerBlock;
  current: boolean;
  showEnd: boolean;
  onOpen: () => void;
  onMove: (start: number) => void;
  onToggle: () => void;
}) {
  const t = useTranslations("planner");
  const duration = useDuration();
  const cat = CATEGORIES[block.category];
  const Icon = cat.icon;
  const drag = useRef<{ y: number; moved: boolean } | null>(null);
  const [dy, setDy] = useState(0);
  const shift = snap((dy / PX_PER_STEP) * STEP);
  const start = clampStart(block.start_min + shift, block.duration_min);
  const done = block.status === "done";
  const skipped = block.status === "skipped";
  const height = pillHeight(block.duration_min);

  function down(e: PointerEvent<HTMLButtonElement>) {
    if (skipped) return;
    drag.current = { y: e.clientY, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function move(e: PointerEvent<HTMLButtonElement>) {
    if (!drag.current) return;
    const d = e.clientY - drag.current.y;
    if (Math.abs(d) > 6) drag.current.moved = true;
    if (drag.current.moved) setDy(d);
  }
  function up() {
    const moved = drag.current?.moved;
    drag.current = null;
    setDy(0);
    if (moved && start !== block.start_min) onMove(start);
    if (!moved) onOpen();
  }
  function key(e: KeyboardEvent<HTMLButtonElement>) {
    if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
    e.preventDefault();
    onMove(clampStart(block.start_min + (e.key === "ArrowUp" ? -STEP : STEP), block.duration_min));
  }

  return (
    <li className="grid grid-cols-[2.75rem_3rem_minmax(0,1fr)_2.75rem] items-stretch gap-x-2.5" data-testid="planner-block">
      <div className="flex flex-col justify-between py-0.5 text-right text-xs tabular-nums">
        <span className={cn("font-medium", dy !== 0 && "text-sky")}>{hm(start)}</span>
        {showEnd && dy === 0 && <span className="text-muted-foreground">{hm(start + block.duration_min)}</span>}
      </div>
      <div className="relative flex justify-center py-1">
        <Connector />
        <button
          type="button"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={() => {
            drag.current = null;
            setDy(0);
          }}
          onKeyDown={key}
          onClick={(e) => e.detail === 0 && onOpen()}
          aria-label={t("pillLabel", { title: block.title, time: hm(block.start_min) })}
          style={{ height, transform: dy ? `translateY(${dy}px)` : undefined }}
          className={cn(
            "relative z-10 flex w-11 touch-none items-start justify-center rounded-full pt-3 shadow-sm outline-none select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
            skipped ? "cursor-default bg-muted text-muted-foreground" : cn(cat.pill, "cursor-grab active:cursor-grabbing"),
            done && "opacity-60",
            dy !== 0 && "z-20 shadow-lg",
            current && !done && "ring-2 ring-sky ring-offset-2 ring-offset-background",
          )}
        >
          <Icon className="size-5" />
        </button>
      </div>
      <button type="button" onClick={onOpen} className="min-w-0 rounded-lg py-1.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <span className={cn("block font-medium break-words", (done || skipped) && "text-muted-foreground line-through decoration-1")}>
          {block.title}
        </span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-muted-foreground">
          <span className="tabular-nums">
            {hm(block.start_min)}–{hm(block.start_min + block.duration_min)}
          </span>
          <span aria-hidden>·</span>
          <span>{duration(block.duration_min)}</span>
          {block.routine_id && <Repeat className="size-3.5" aria-label={t("repeats")} />}
          {block.source === "chat" && <span className="rounded-full bg-muted px-1.5">{t("fromChat")}</span>}
          {skipped && <span>{t("skipped")}</span>}
          {current && !done && <span className="font-medium text-sky">{t("nowDoing")}</span>}
        </span>
        {block.note && <span className="mt-1 block text-xs break-words text-muted-foreground">{block.note}</span>}
      </button>
      <div className="flex items-start justify-center pt-2.5">
        {!skipped && (
          <button
            type="button"
            role="checkbox"
            aria-checked={done}
            aria-label={t("markDone", { title: block.title })}
            onClick={onToggle}
            className={cn(
              "relative hit-area flex size-7 items-center justify-center rounded-full border-2 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring",
              done ? cn(cat.pill, "border-transparent") : "border-input hover:border-foreground/40",
            )}
          >
            {done && <Check className="size-4" strokeWidth={3} />}
          </button>
        )}
      </div>
    </li>
  );
}

function AgentRow({ run }: { run: PlannerAgentRun }) {
  const t = useTranslations("planner");
  return (
    <li className="grid grid-cols-[2.75rem_3rem_minmax(0,1fr)_2.75rem] gap-x-2.5" data-testid="planner-agent-run">
      <span className="py-1 text-right text-xs text-muted-foreground tabular-nums">{hm(run.start_min)}</span>
      <div className="relative flex justify-center py-1">
        <Connector dashed />
        <span className="relative z-10 flex size-9 items-center justify-center rounded-full border border-dashed border-muted-foreground/50 bg-card text-muted-foreground">
          <Bot className="size-4" />
        </span>
      </div>
      <div className="min-w-0 py-1.5">
        <span className="block text-sm break-words text-muted-foreground">{run.title}</span>
        <span className="text-xs text-muted-foreground">
          {run.every_hours ? t("agentsEvery", { n: run.every_hours }) : t("agentsDo")}
        </span>
      </div>
    </li>
  );
}

export function Timeline({
  blocks,
  runs,
  now,
  onOpen,
  onAddAt,
  onMove,
  onToggle,
}: {
  blocks: PlannerBlock[];
  runs: PlannerAgentRun[];
  now: number | null;
  onOpen: (b: PlannerBlock) => void;
  onAddAt: (start: number) => void;
  onMove: (b: PlannerBlock, start: number) => void;
  onToggle: (b: PlannerBlock) => void;
}) {
  const t = useTranslations("planner");
  const duration = useDuration();
  const rows = timelineRows(blocks, runs, now);
  return (
    <ol aria-label={t("timelineLabel")} className="isolate flex flex-col">
      {rows.map((row, index) => {
        if (row.kind === "block") {
          const b = row.block;
          const current = now !== null && b.status !== "skipped" && now >= b.start_min && now < b.start_min + b.duration_min;
          return (
            <BlockRow
              key={b.id}
              block={b}
              current={current}
              showEnd={showsEnd(rows, index)}
              onOpen={() => onOpen(b)}
              onMove={(start) => onMove(b, start)}
              onToggle={() => onToggle(b)}
            />
          );
        }
        if (row.kind === "agent") return <AgentRow key={`a${row.run.schedule_id}`} run={row.run} />;
        if (row.kind === "now") {
          return (
            <li key="now" className="grid grid-cols-[2.75rem_minmax(0,1fr)] items-center gap-x-2.5 py-1" aria-label={t("nowAt", { time: hm(row.at) })}>
              <span className="rounded-full bg-destructive px-1 py-0.5 text-center text-[11px] font-semibold text-destructive-foreground tabular-nums">
                {hm(row.at)}
              </span>
              <span aria-hidden className="h-0.5 rounded-full bg-destructive/70" />
            </li>
          );
        }
        return (
          <li key={`g${row.at}`} className="grid grid-cols-[2.75rem_3rem_minmax(0,1fr)_2.75rem] gap-x-2.5">
            <span />
            <div className="relative flex justify-center">
              <Connector dashed />
            </div>
            <button
              type="button"
              onClick={() => onAddAt(row.at)}
              className="group flex min-h-11 items-center gap-2 rounded-lg px-2 text-left text-xs text-muted-foreground outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="flex-1">{t("free", { time: duration(row.minutes) })}</span>
              <span className="flex items-center gap-1 font-medium text-foreground/70 group-hover:text-foreground">
                <Plus className="size-3.5" /> {t("addHere", { time: hm(row.at) })}
              </span>
            </button>
            <span />
          </li>
        );
      })}
    </ol>
  );
}
