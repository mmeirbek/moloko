"use client";

import type { AgentOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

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
import { DropTaskPrompt, OfficeRoster } from "./office-roster";
import type { DropPrompt } from "./roster-drag";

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
  const [prompt, setPrompt] = useState<DropPrompt | null>(null);
  const mapRef = useRef<HTMLDivElement>(null);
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
      ref={mapRef}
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
      {prompt && !compact && (
        <DropTaskPrompt
          key={prompt.agentId}
          prompt={prompt}
          onDone={() => setPrompt(null)}
        />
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

  const newAgent = (
    <Button
      variant="outline"
      size="icon"
      className="size-11"
      onClick={() => setAdding((v) => !v)}
      aria-expanded={adding}
      aria-label={t("newAgent")}
      title={t("newAgent")}
      data-testid="add-agent"
    >
      <UserPlus />
    </Button>
  );

  return (
    <div className="flex flex-col gap-3">
      <p className="min-w-0 text-sm text-muted-foreground" data-testid="office-summary">
        {t("summary.agents", { count: views.length })}
        {byState.working > 0 && <> · {t("summary.working", { count: byState.working })}</>}
        {byState.needsOwner > 0 && (
          <>
            {" · "}
            <span className="font-semibold text-amber-700 dark:text-amber-300">{t("summary.waiting", { count: byState.needsOwner })}</span>
          </>
        )}
      </p>

      {shown.length === 0 && (
        <div className="flex flex-col items-start gap-3 rounded-xl bg-card p-4 pixel-frame sm:flex-row sm:items-center" data-testid="office-empty">
          <p className="min-w-0 flex-1 text-sm">{t("emptyAgents")}</p>
          <Button asChild>
            <Link href="/office/agents/new">
              <UserPlus /> {t("hire")}
            </Link>
          </Button>
        </div>
      )}

      {adding && (
        <AgentPalette
          onClose={() => setAdding(false)}
          onAdded={(id) => {
            setAdding(false);
            select(id);
          }}
        />
      )}

      {/* Laptop: the roster beside the map; phone: one row above it. */}
      <div className="flex flex-col gap-3 lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:items-start">
        <OfficeRoster
          agents={listed.map((v) => ({ id: v.id, name: v.name, state: v.state, tag: hud[v.id]?.tag }))}
          mapRef={mapRef}
          onDrop={setPrompt}
          end={newAgent}
        />
        {map}
      </div>

      {selectedAgent && selectedView && phone && (
        <AgentSheet phone onClose={() => select(null)}>
          <AgentInspector agent={selectedAgent} state={selectedView.state} onClose={() => select(null)} className="pt-1" />
        </AgentSheet>
      )}
    </div>
  );
}
