"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import {
  useEffect,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type RefObject,
} from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { agentKeys, runAgent, taskKeys } from "@/lib/api/agents";
import { cn } from "@/lib/utils";

import type { OfficeState } from "./model/state";
import { PixelPortrait } from "./pixel-portrait";
import { assignDropped, heldLongEnough, LONG_PRESS_MS, moved, press, released, type DropPrompt, type Press } from "./roster-drag";

export const STATE_CHIP: Record<OfficeState, string> = {
  needsOwner: "bg-amber-300 text-amber-950",
  working: "bg-sky-500/15 text-sky-800 dark:text-sky-200",
  paused: "bg-muted text-muted-foreground",
  done: "bg-emerald-500/15 text-emerald-800 dark:text-emerald-200",
  idle: "bg-muted text-muted-foreground",
};

export interface RosterAgent {
  id: string;
  name: string;
  state: OfficeState;
  tag?: string | null;
}

const preventScroll = (e: TouchEvent) => e.preventDefault();

/**
 * The agents next to the map (laptop: a column; phone: one row above it that scrolls sideways).
 * A tap opens the agent's settings; dragging one onto the map (long press on a phone) asks for
 * a task.
 */
export function OfficeRoster({
  agents,
  mapRef,
  onDrop,
  end,
}: {
  agents: RosterAgent[];
  mapRef: RefObject<HTMLElement | null>;
  onDrop: (prompt: DropPrompt) => void;
  /** after the agents: the «+» for a new agent */
  end?: ReactNode;
}) {
  const t = useTranslations("office");
  const router = useRouter();
  const pressRef = useRef<(Press & { id: string }) | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const [ghost, setGhost] = useState<{ id: string; x: number; y: number; over: boolean } | null>(null);

  const overMap = (x: number, y: number) => {
    const r = mapRef.current?.getBoundingClientRect();
    return !!r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  };
  const stop = () => {
    window.clearTimeout(timer.current);
    document.removeEventListener("touchmove", preventScroll);
    pressRef.current = null;
    setGhost(null);
  };
  useEffect(() => stop, []);

  const pickUp = (p: Press & { id: string }, x: number, y: number) => {
    p.dragging = true;
    // iOS: once an agent is held, the finger moves it instead of scrolling the page.
    document.addEventListener("touchmove", preventScroll, { passive: false });
    setGhost({ id: p.id, x, y, over: overMap(x, y) });
  };

  const handlers = (agent: RosterAgent) => ({
    onPointerDown: (e: ReactPointerEvent) => {
      if (e.button !== 0) return;
      const p = { ...press(e.pointerType, e.clientX, e.clientY, Date.now()), id: agent.id };
      pressRef.current = p;
      if (e.pointerType === "touch") {
        const { clientX: x, clientY: y } = e;
        timer.current = window.setTimeout(() => {
          if (pressRef.current === p && heldLongEnough(p, Date.now())) pickUp(p, x, y);
        }, LONG_PRESS_MS);
      }
    },
    onPointerMove: (e: ReactPointerEvent) => {
      const p = pressRef.current;
      if (!p || p.id !== agent.id) return;
      const what = moved(p, e.clientX, e.clientY, Date.now());
      if (what === "scroll") return stop();
      if (what !== "drag") return;
      if (!p.dragging) {
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
        pickUp(p, e.clientX, e.clientY);
      } else setGhost({ id: p.id, x: e.clientX, y: e.clientY, over: overMap(e.clientX, e.clientY) });
    },
    onPointerUp: (e: ReactPointerEvent) => {
      const p = pressRef.current;
      if (!p || p.id !== agent.id) return;
      const what = released(p, overMap(e.clientX, e.clientY));
      stop();
      if (what === "tap") router.push(`/office/agents/${agent.id}`);
      if (what === "drop") onDrop({ agentId: agent.id, name: agent.name });
    },
    onPointerCancel: stop,
    onContextMenu: (e: ReactMouseEvent) => e.preventDefault(),
  });

  const dragged = ghost ? agents.find((a) => a.id === ghost.id) : undefined;

  return (
    <section aria-label={t("list")} className="min-w-0" data-testid="office-roster">
      <p className="mb-1.5 hidden text-xs text-muted-foreground lg:block">{t("rosterHint")}</p>
      <ul className="flex gap-1.5 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
        {agents.map((a) => (
          <li key={a.id} className="shrink-0 lg:shrink">
            <button
              type="button"
              {...handlers(a)}
              title={t("rosterItemHint")}
              aria-label={`${a.name} — ${t(`state.${a.state}`)}. ${t("rosterItemHint")}`}
              className={cn(
                "flex min-h-11 w-full min-w-0 cursor-grab touch-pan-x items-center gap-2 rounded-full border py-1 pr-3 pl-1 text-left text-sm select-none hover:bg-accent/60 active:cursor-grabbing lg:rounded-lg",
                "[-webkit-touch-callout:none]",
                ghost?.id === a.id && "opacity-40",
              )}
              data-testid={`roster-${a.id}`}
            >
              <PixelPortrait agentId={a.id} size={28} className="pointer-events-none rounded-full" />
              <span className="max-w-32 min-w-0 truncate font-medium lg:max-w-none lg:flex-1">{a.name}</span>
              <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs whitespace-nowrap", STATE_CHIP[a.state])}>
                {t(`state.${a.state}`)}
              </span>
              {a.tag && a.state !== "needsOwner" && (
                <span className="shrink-0 text-xs whitespace-nowrap text-muted-foreground tabular-nums max-lg:hidden">{a.tag}</span>
              )}
            </button>
          </li>
        ))}
        {end && <li className="shrink-0">{end}</li>}
      </ul>
      {ghost && dragged && (
        <div
          aria-hidden
          className={cn(
            "pointer-events-none fixed z-50 flex -translate-x-1/2 -translate-y-1/2 items-center gap-2 rounded-full border bg-card py-1 pr-3 pl-1 text-sm shadow-lg",
            ghost.over && "ring-2 ring-sky-400",
          )}
          style={{ left: ghost.x, top: ghost.y }}
        >
          <PixelPortrait agentId={dragged.id} size={28} className="rounded-full" />
          {dragged.name}
        </div>
      )}
    </section>
  );
}

/** Where an agent was dropped: «Поручить» a task, or «Без задачи» (it just strolls in the office). */
export function DropTaskPrompt({ prompt, onDone }: { prompt: DropPrompt; onDone: () => void }) {
  const t = useTranslations("office");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const assign = useMutation({
    mutationFn: (text: string) => assignDropped(prompt, text, runAgent),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: agentKeys.all });
      void queryClient.invalidateQueries({ queryKey: taskKeys.all });
      onDone();
    },
  });
  return (
    <form
      role="dialog"
      aria-label={t("dropTitle", { name: prompt.name })}
      // phone: the map is taller than the screen, so the prompt sits at its top, in view
      className="absolute inset-x-2 top-2 z-10 flex flex-col gap-2 rounded-xl border bg-card p-3 shadow-xl sm:inset-x-auto sm:top-auto sm:bottom-2 sm:left-1/2 sm:w-96 sm:-translate-x-1/2"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim()) assign.mutate(title);
      }}
      data-testid="drop-prompt"
    >
      <p className="text-sm font-medium">{t("dropTitle", { name: prompt.name })}</p>
      <Input
        autoFocus
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        placeholder={t("dropPlaceholder")}
        aria-label={t("dropPlaceholder")}
        maxLength={300}
      />
      {assign.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(assign.error).message}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={() => assign.mutate("")} disabled={assign.isPending}>
          {t("dropNoTask")}
        </Button>
        <Button type="submit" disabled={!title.trim() || assign.isPending}>
          {t("dropAssign")}
        </Button>
      </div>
    </form>
  );
}
