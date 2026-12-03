"use client";

import type { AgentOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { UserPlus } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

import { canDrop, readDrop, useAddToOffice } from "./add-to-office";
import { AgentInspector } from "./agent-inspector";
import { AgentPalette } from "./agent-palette";
import { AgentSheet, usePhone } from "./agent-sheet";
import { officeHud, type HudWords } from "./hud";
import { behaviourFor, factsOf, failedLately, officeStateOf, STATE_ORDER, type OfficeState } from "./model/state";
import { OfficeCanvas, type OfficeAgentView } from "./office-canvas";
import { PixelPortrait } from "./pixel-portrait";

/** Who is in the office: the owner's agents and the Orchestrator (old temporary subagents
 *  from before 2026-11-02 never come back). */
export function officeAgents(agents: AgentOut[]): AgentOut[] {
  return agents.filter((a) => !a.archived_at && a.agent_type !== "subagent");
}

/** The clock "done" is measured against: ticks every 30 s. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(id);
  }, []);
  return now;
}

const STATE_CHIP: Record<OfficeState, string> = {
  needsOwner: "bg-amber-300 text-amber-950",
  working: "bg-sky-500/15 text-sky-800 dark:text-sky-200",
  paused: "bg-muted text-muted-foreground",
  done: "bg-emerald-500/15 text-emerald-800 dark:text-emerald-200",
  idle: "bg-muted text-muted-foreground",
};

/**
 * The pixel office (art from Pixel Agents): the owner's agents at their desks, in the lounge or
 * in line at the owner's desk. A tap on a character opens its panel (a bottom sheet on phones).
 * `compact` (the island): only the map; a tap calls `onSelect`.
 */
export function OfficeView({
  compact = false,
  onSelect,
}: {
  compact?: boolean;
  /** A character was tapped (the island gives that agent the next task). */
  onSelect?: (agentId: string | null) => void;
}) {
  const t = useTranslations("office");
  const toMessage = useErrorMessage();
  const phone = usePhone();
  const now = useNow();
  const [selected, setSelected] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [dropping, setDropping] = useState(false);
  const agentsById = useRealtimeStore((s) => s.agents);
  const tasks = useRealtimeStore((s) => s.tasks);
  const runs = useRealtimeStore((s) => s.runs);
  const lastMessage = useRealtimeStore((s) => s.lastMessage);
  const approvals = useRealtimeStore((s) => s.approvals);

  const shown = useMemo(() => officeAgents(Object.values(agentsById)), [agentsById]);
  const views = useMemo<OfficeAgentView[]>(
    () =>
      shown.map((a) => {
        const facts = factsOf(a, tasks, approvals, now);
        const state = officeStateOf(a.status, facts);
        const behaviour = behaviourFor(state, { reviewing: a.status === "reviewing", failed: failedLately(a.status, facts) });
        return { id: a.id, name: a.name, status: a.status, state, behaviour, label: `${a.name} — ${t(`state.${state}`)}` };
      }),
    [shown, tasks, approvals, now, t],
  );
  const byState = useMemo(() => {
    const count: Record<OfficeState, number> = { needsOwner: 0, working: 0, paused: 0, done: 0, idle: 0 };
    for (const v of views) count[v.state]++;
    return count;
  }, [views]);
  const listed = useMemo(
    () => [...views].sort((a, b) => STATE_ORDER[a.state] - STATE_ORDER[b.state] || a.name.localeCompare(b.name)),
    [views],
  );
  const hudWords = useMemo<HudWords>(() => ({ step: (step) => t("hud.step", { step }), approval: t("hud.approval") }), [t]);
  const hud = useMemo(
    () => officeHud(shown, { tasks, runs, lastMessage, approvals }, hudWords),
    [shown, tasks, runs, lastMessage, approvals, hudWords],
  );
  const addToOffice = useAddToOffice((id) => {
    if (!compact) setSelected(id);
  });

  const select = (id: string | null) => {
    setSelected(id);
    onSelect?.(id);
  };
  const selectedAgent = selected ? agentsById[selected] : undefined;
  const selectedView = views.find((v) => v.id === selected);
  const ownerLabel = byState.needsOwner > 0 ? t("ownerDeskWaiting", { count: byState.needsOwner }) : t("ownerDesk");

  const map = (
    <div
      data-testid="pixel-office"
      role="group"
      aria-label={t("canvasLabel", { count: shown.length })}
      onDragOver={(e) => {
        if (!canDrop(e)) return;
        e.preventDefault(); // allow the drop
        e.dataTransfer.dropEffect = "copy";
        setDropping(true);
      }}
      onDragLeave={() => setDropping(false)}
      onDrop={(e) => {
        setDropping(false);
        const item = readDrop(e);
        if (!item) return;
        e.preventDefault();
        addToOffice.mutate(item);
      }}
      className={cn(
        "relative overflow-hidden rounded-xl border bg-muted/40 select-none",
        compact && "h-full min-h-0",
        dropping && "ring-2 ring-sky-400",
      )}
    >
      <OfficeCanvas
        agents={views}
        selected={selected}
        onSelect={(id) => select(id)}
        compact={compact}
        ownerLabel={ownerLabel}
        className={compact ? "h-full" : undefined}
      />
      {dropping && (
        <p className="pointer-events-none absolute inset-x-0 top-3 text-center text-sm font-medium">{t("dropHere")}</p>
      )}
      {addToOffice.error && (
        <p role="alert" className="absolute inset-x-3 top-3 rounded-md bg-destructive px-3 py-2 text-xs text-white">
          {toMessage(addToOffice.error).message}
        </p>
      )}
      {shown.length === 0 && !compact && (
        <p className="pointer-events-none absolute inset-x-0 bottom-3 px-3 text-center text-sm text-muted-foreground">
          {t("emptyAgents")}
        </p>
      )}
      {selectedAgent && selectedView && !compact && !phone && (
        <AgentSheet phone={false} onClose={() => select(null)}>
          <AgentInspector
            agent={selectedAgent}
            state={selectedView.state}
            onClose={() => select(null)}
            className="max-h-full rounded-xl border shadow-xl"
          />
        </AgentSheet>
      )}
    </div>
  );

  if (compact) return map;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="min-w-0 flex-1 text-sm text-muted-foreground" data-testid="office-summary">
          {t("summary.agents", { count: views.length })}
          {byState.working > 0 && <> · {t("summary.working", { count: byState.working })}</>}
          {byState.needsOwner > 0 && (
            <>
              {" · "}
              <span className="font-semibold text-amber-700 dark:text-amber-300">
                {t("summary.waiting", { count: byState.needsOwner })}
              </span>
            </>
          )}
        </p>
        <Button variant="outline" onClick={() => setAdding((v) => !v)} aria-expanded={adding} data-testid="add-agent">
          <UserPlus /> <span className="hidden sm:inline">{t("addAgent")}</span>
        </Button>
      </div>

      {adding && (
        <AgentPalette
          onClose={() => setAdding(false)}
          onAdded={(id) => {
            setAdding(false);
            select(id);
          }}
        />
      )}

      {map}

      {/* The same as text: who needs the owner first. For screen readers and a quick look. */}
      <ul className="flex flex-col gap-1.5 sm:flex-row sm:flex-wrap" aria-label={t("list")}>
        {listed.map((v) => (
          <li key={v.id} className="min-w-0">
            <button
              type="button"
              onClick={() => select(v.id)}
              className={cn(
                "flex w-full min-w-0 items-center gap-2 rounded-lg border py-1.5 pr-3 pl-1.5 text-left text-sm sm:w-auto sm:rounded-full",
                selected === v.id ? "border-primary bg-primary/5" : "hover:bg-accent/60",
              )}
            >
              <PixelPortrait agentId={v.id} size={24} className="rounded-full" />
              <span className="min-w-0 flex-1 truncate font-medium sm:max-w-40 sm:flex-none">{v.name}</span>
              <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs whitespace-nowrap", STATE_CHIP[v.state])}>
                {t(`state.${v.state}`)}
              </span>
              {hud[v.id]?.tag && v.state !== "needsOwner" && (
                <span className="shrink-0 text-xs whitespace-nowrap text-muted-foreground tabular-nums">{hud[v.id]!.tag}</span>
              )}
            </button>
          </li>
        ))}
      </ul>

      {selectedAgent && selectedView && phone && (
        <AgentSheet phone onClose={() => select(null)}>
          <AgentInspector agent={selectedAgent} state={selectedView.state} onClose={() => select(null)} className="pt-1" />
        </AgentSheet>
      )}
    </div>
  );
}
