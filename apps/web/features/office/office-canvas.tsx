"use client";

import { useTranslations } from "next-intl";
import { useTheme } from "next-themes";
import { useEffect, useMemo, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import { labelWidth, placeLabels, type LabelIn } from "./model/labels";
import { layoutFor, TILE, type Layout } from "./model/layout";
import { OfficeSim } from "./model/sim";
import { STATE_ORDER, type Behaviour, type OfficeState } from "./model/state";
import { loadArt, themed, type Art, type Theme } from "./render/assets";
import { drawScene, spriteOrigin } from "./render/draw";

export interface OfficeAgentView {
  id: string;
  name: string;
  status: string;
  state: OfficeState;
  behaviour: Behaviour;
  /** "Имя — работает": the character's accessible name */
  label: string;
}

/** Whole device pixels per art pixel when that fills at least this share of the width. */
const MIN_FILL = 0.8;
const MAX_CSS_ZOOM = 4;
const TAG_H = 18;
/** Frame interval while nobody walks (the slowest sprite animations change every 250 ms). */
const CALM_MS = 125;
/** How often the world is stepped while the canvas is scrolled out of view. */
const OFF_SCREEN_MS = 250;

type OfficeProbe = HTMLCanvasElement & { officeState?: () => unknown };

/** Device pixels per art pixel for a box of this size (CSS px). */
export function zoomFor(width: number, height: number | null, worldW: number, worldH: number, dpr: number): number {
  let exact = (width * dpr) / worldW;
  if (height !== null) exact = Math.min(exact, (height * dpr) / worldH);
  exact = Math.min(exact, MAX_CSS_ZOOM * dpr);
  const whole = Math.floor(exact);
  return whole >= 1 && whole >= exact * MIN_FILL ? whole : Math.max(0.5, exact);
}

type Nodes = Map<string, { hit: HTMLButtonElement | null; tag: HTMLSpanElement | null }>;

/** Moves the buttons and name tags over the characters (every frame, without React). */
function placeDom(
s: OfficeSim,
list: OfficeAgentView[],
sel: string | null,
k: number,
width: number,
nodes: Nodes,
ownerTag: HTMLSpanElement | null,
ownerLabel: string,
) {
  const tags: LabelIn[] = [];
  const queue = s.waiting();
  for (const a of list) {
    const c = s.chars.get(a.id);
    const n = nodes.get(a.id);
    if (!c || !n) continue;
    const o = spriteOrigin(c);
    if (n.hit) {
      n.hit.style.transform = `translate(${Math.round((o.x + 1) * k)}px, ${Math.round((o.y + 2) * k)}px)`;
      n.hit.style.width = `${Math.round(14 * k)}px`;
      n.hit.style.height = `${Math.round(30 * k)}px`;
    }
    // queued agents after the first share the owner's tag instead of their own
    const hidden = a.state === "needsOwner" && queue.indexOf(a.id) > 0 && a.id !== sel;
    if (!hidden) {
      tags.push({
        id: a.id,
        x: (o.x + 8) * k,
        y: (o.y + 32) * k - 2,
        w: labelWidth(a.name),
        h: TAG_H,
        priority: a.id === sel ? -1 : STATE_ORDER[a.state],
      });
    }
  }
  const owner = s.layout.owner;
  const ownerX = (owner.col * TILE + 8) * k;
  const ownerY = ((s.layout.queue[0]?.row ?? owner.row) + 1) * TILE * k + 2; // under the line of waiting agents
  tags.push({ id: "__owner", x: ownerX, y: ownerY, w: labelWidth(ownerLabel, 24), h: TAG_H, priority: -0.5 });
  const shown = placeLabels(tags, width);
  for (const a of list) {
    const tag = nodes.get(a.id)?.tag;
    const c = s.chars.get(a.id);
    if (!tag || !c) continue;
    const x = shown.get(a.id);
    if (x === undefined) {
      tag.style.visibility = "hidden";
      continue;
    }
    const o = spriteOrigin(c);
    tag.style.visibility = "visible";
    tag.style.transform = `translate(calc(${Math.round(x)}px - 50%), ${Math.round((o.y + 32) * k - 2)}px)`;
  }
  if (ownerTag) {
    const x = shown.get("__owner");
    ownerTag.style.visibility = x === undefined ? "hidden" : "visible";
    ownerTag.style.transform = `translate(calc(${Math.round(x ?? ownerX)}px - 50%), ${Math.round(ownerY)}px)`;
  }
}

/**
 * The office map: a pixel canvas (drawn by render/draw.ts from model/sim.ts) with a DOM layer on
 * top — a button over every character (tap / click / keyboard) and name tags that never overlap.
 */
export function OfficeCanvas({
  agents,
  selected,
  onSelect,
  compact = false,
  ownerLabel,
  className,
}: {
  agents: OfficeAgentView[];
  selected: string | null;
  onSelect: (id: string) => void;
  compact?: boolean;
  /** the tag over the owner's desk, e.g. "Твой стол · 2 ждут" */
  ownerLabel: string;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const nodes = useRef<Nodes>(new Map());
  const ownerTag = useRef<HTMLSpanElement>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [art, setArt] = useState<Art | null>(null);
  const [failed, setFailed] = useState(false);
  const t = useTranslations("office");
  const { resolvedTheme } = useTheme();
  const theme: Theme = resolvedTheme === "dark" ? "dark" : "light";

  useEffect(() => {
    let live = true;
    loadArt()
      .then((a) => live && setArt(a))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const layout: Layout | null = useMemo(
    () => (size ? layoutFor(size.w, compact ? size.h : size.w * 2) : null),
    [size, compact],
  );
  const sim = useMemo(() => (layout ? new OfficeSim(layout) : null), [layout]);
  const dpr = typeof window === "undefined" ? 1 : Math.min(3, window.devicePixelRatio || 1);
  const zoom = layout && size ? zoomFor(size.w, compact ? size.h : null, layout.cols * TILE, layout.rows * TILE, dpr) : 1;
  const css = zoom / dpr;
  const worldW = (layout?.cols ?? 0) * TILE;
  const worldH = (layout?.rows ?? 0) * TILE;

  // Store → characters; `wake` redraws at once when something starts to move.
  const wake = useRef(() => {});
  const latest = useRef({ agents, selected, theme, css, ownerLabel });
  useEffect(() => {
    latest.current = { agents, selected, theme, css, ownerLabel };
  });
  useEffect(() => {
    sim?.sync(agents.map((a) => ({ id: a.id, state: a.state, behaviour: a.behaviour })));
    wake.current();
  }, [sim, agents]);

  // The frame loop: step, draw, move the DOM layer. Every frame only while something moves; a few
  // frames a second while everyone sits or stands (typing, screens); off screen it only steps the
  // world, so agents are where they should be when the office scrolls back into view.
  useEffect(() => {
    const cv = canvas.current;
    if (!cv || !sim || !art || !layout) return;
    cv.width = Math.round(worldW * zoom);
    cv.height = Math.round(worldH * zoom);
    const ctx = cv.getContext("2d")!;
    ctx.setTransform(zoom, 0, 0, zoom, 0, 0);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let visible = true;
    let last = performance.now();
    const start = last;
    const tick = (now: number) => {
      raf = 0;
      timer = undefined;
      const dt = Math.max(0, Math.min(visible ? 0.1 : 1, (now - last) / 1000));
      last = now;
      const { selected, theme, css, agents, ownerLabel } = latest.current;
      sim.step(reduced ? dt * 2 : dt);
      if (visible) {
        drawScene({ ctx, art, tiles: themed(art, theme), theme, sim, t: reduced ? 0 : Math.max(0, now - start) / 1000, selected });
      }
      placeDom(sim, agents, selected, css, worldW * css, nodes.current, ownerTag.current, ownerLabel);
      schedule();
    };
    const schedule = () => {
      if (!visible) timer = setTimeout(() => tick(performance.now()), OFF_SCREEN_MS);
      else if (sim.moving()) raf = requestAnimationFrame(tick);
      else timer = setTimeout(() => (raf = requestAnimationFrame(tick)), CALM_MS);
    };
    const now = () => {
      cancelAnimationFrame(raf);
      clearTimeout(timer);
      raf = requestAnimationFrame(tick);
    };
    wake.current = () => visible && now();
    const io = new IntersectionObserver(([e]) => {
      visible = e?.isIntersecting ?? true;
      now();
    });
    io.observe(cv);
    // what the E2E tests read (e2e/tests/helpers.ts officeState); computed only when asked
    (cv as OfficeProbe).officeState = () => {
      const { agents, css } = latest.current;
      return [...sim.chars.values()].map((c) => ({
        id: c.id,
        status: agents.find((a) => a.id === c.id)?.status ?? "",
        state: c.state,
        pose: c.pose,
        x: Math.round(c.x * css),
        y: Math.round((c.y - 12) * css),
      }));
    };
    raf = requestAnimationFrame(tick);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
      clearTimeout(timer);
      wake.current = () => {};
      delete (cv as OfficeProbe).officeState;
    };
  }, [sim, art, layout, zoom, worldW, worldH]);

  const ref = (id: string, part: "hit" | "tag") => (el: HTMLButtonElement | HTMLSpanElement | null) => {
    const n = nodes.current.get(id) ?? { hit: null, tag: null };
    if (part === "hit") n.hit = el as HTMLButtonElement | null;
    else n.tag = el as HTMLSpanElement | null;
    if (!n.hit && !n.tag) nodes.current.delete(id);
    else nodes.current.set(id, n);
  };

  return (
    <div ref={box} className={cn("relative w-full", compact ? "h-full min-h-48" : "", className)}>
      {/* nothing sized before the first measure: no style attributes in the server HTML (CSP) */}
      {!layout && !compact && <div className="aspect-[13/23] w-full sm:aspect-[26/14]" />}
      {layout && (
      <div
        className="relative mx-auto"
        style={{ width: Math.round(worldW * css), height: Math.round(worldH * css) }}
      >
        <canvas
          ref={canvas}
          aria-hidden
          className="absolute inset-0 size-full [image-rendering:pixelated]"
          style={{ width: Math.round(worldW * css), height: Math.round(worldH * css) }}
        />
        {art &&
          agents.map((a) => (
            <button
              key={a.id}
              ref={ref(a.id, "hit")}
              type="button"
              aria-label={a.label}
              aria-pressed={selected === a.id}
              data-agent={a.id}
              onClick={() => {
                sim?.hop(a.id);
                wake.current();
                onSelect(a.id);
              }}
              className="absolute top-0 left-0 cursor-pointer rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          ))}
        {art &&
          agents.map((a) => (
            <span
              key={a.id}
              ref={ref(a.id, "tag")}
              aria-hidden
              className={cn(
                "pointer-events-none absolute top-0 left-0 max-w-24 truncate rounded-full px-1.5 text-[11px] leading-[18px] font-medium whitespace-nowrap shadow-sm",
                a.state === "needsOwner"
                  ? "bg-amber-300 text-amber-950"
                  : selected === a.id
                    ? "bg-primary text-primary-foreground"
                    : "bg-black/65 text-white",
              )}
              style={{ visibility: "hidden" }}
            >
              {a.name}
            </span>
          ))}
        {art && (
          <span
            ref={ownerTag}
            aria-hidden
            className="pointer-events-none absolute top-0 left-0 rounded-full border border-amber-500/60 bg-amber-50 px-1.5 text-[11px] leading-[18px] font-semibold whitespace-nowrap text-amber-900 shadow-sm"
            style={{ visibility: "hidden" }}
          >
            {ownerLabel}
          </span>
        )}
      </div>
      )}
      {failed && <p className="p-4 text-center text-sm text-muted-foreground">{t("failed")}</p>}
    </div>
  );
}
