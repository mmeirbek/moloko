"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { niceScale, OTHER, shortNumber, type ChartSpec } from "./chart-spec";

/**
 * A ```chart block drawn as a chart (chart-spec.ts parses it). Plain SVG, no library: bars,
 * lines and a donut, a legend for two or more series, a tooltip on hover or tap, and a table
 * view of the same numbers. Categorical colours in a fixed order (validated light/dark pairs).
 */

const FILL = [
  "fill-[#257de0] dark:fill-[#338ced]",
  "fill-[#f47230] dark:fill-[#e76624]",
  "fill-[#00b894] dark:fill-[#00a888]",
  "fill-[#f2a600] dark:fill-[#d28e05]",
  "fill-[#ee7fac] dark:fill-[#e24d8b]",
  "fill-[#008a17] dark:fill-[#0aac23]",
  "fill-[#6a4ce2] dark:fill-[#9887ef]",
  "fill-[#ec4647] dark:fill-[#eb6263]",
];
const STROKE = [
  "stroke-[#257de0] dark:stroke-[#338ced]",
  "stroke-[#f47230] dark:stroke-[#e76624]",
  "stroke-[#00b894] dark:stroke-[#00a888]",
  "stroke-[#f2a600] dark:stroke-[#d28e05]",
  "stroke-[#ee7fac] dark:stroke-[#e24d8b]",
  "stroke-[#008a17] dark:stroke-[#0aac23]",
  "stroke-[#6a4ce2] dark:stroke-[#9887ef]",
  "stroke-[#ec4647] dark:stroke-[#eb6263]",
];
const BG = [
  "bg-[#257de0] dark:bg-[#338ced]",
  "bg-[#f47230] dark:bg-[#e76624]",
  "bg-[#00b894] dark:bg-[#00a888]",
  "bg-[#f2a600] dark:bg-[#d28e05]",
  "bg-[#ee7fac] dark:bg-[#e24d8b]",
  "bg-[#008a17] dark:bg-[#0aac23]",
  "bg-[#6a4ce2] dark:bg-[#9887ef]",
  "bg-[#ec4647] dark:bg-[#eb6263]",
];

const H = 260;

/** The plot's width in CSS pixels, so its 11 px labels stay 11 px on a phone. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setWidth(Math.max(240, Math.round(entry.contentRect.width)));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}
const PAD = { top: 12, right: 12, bottom: 28, left: 44 };

function useNames() {
  const t = useTranslations("chat.chart");
  return (name: string) => (name === OTHER ? t("other") : name);
}

function Legend({ items }: { items: { name: string; color: number; value?: string }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map((item) => (
        <li key={`${item.color}-${item.name}`} className="inline-flex items-center gap-1.5">
          <span aria-hidden className={cn("size-2.5 rounded-sm", BG[item.color])} />
          <span className="text-foreground">{item.name}</span>
          {item.value && <span>{item.value}</span>}
        </li>
      ))}
    </ul>
  );
}

function Tooltip({ x, width, children }: { x: number; width: number; children: ReactNode }) {
  // x in viewBox units → percent, kept inside the box
  const left = Math.min(85, Math.max(15, (x / width) * 100));
  return (
    <div
      role="status"
      className="pointer-events-none absolute top-1 z-10 -translate-x-1/2 rounded-lg border bg-card px-2.5 py-1.5 text-xs shadow-md"
      style={{ left: `${left}%` }}
    >
      {children}
    </div>
  );
}

/** Bars and lines on one value axis (never two). */
function XYChart({ spec, value }: { spec: ChartSpec; value: (n: number) => string }) {
  const name = useNames();
  const [hover, setHover] = useState<number | null>(null);
  const { ref, width: W } = useWidth();
  const all = spec.series.flatMap((s) => s.data);
  const scale = niceScale(all);
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const y = (v: number) => PAD.top + plotH - ((v - scale.min) / (scale.max - scale.min)) * plotH;
  const n = spec.labels.length;
  const band = plotW / n;
  const cx = (i: number) => PAD.left + band * (i + 0.5);
  const ticks: number[] = [];
  for (let v = scale.min; v <= scale.max + scale.step / 2; v += scale.step) ticks.push(v);
  // A label every k-th column so they never collide.
  const every = Math.max(1, Math.ceil(n / Math.floor(plotW / 56)));
  const groups = spec.series.length;
  const barW = Math.max(2, Math.min(36, (band * 0.72) / groups - 2));

  return (
    <div className="relative" ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full overflow-visible" role="img" aria-label={spec.title || undefined} onPointerLeave={() => setHover(null)}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} className={cn(v === 0 ? "stroke-foreground/30" : "stroke-border")} strokeWidth={1} />
            <text x={PAD.left - 8} y={y(v)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[11px]">
              {shortNumber(v)}
            </text>
          </g>
        ))}
        {spec.labels.map((label, i) =>
          i % every === 0 ? (
            <text key={i} x={cx(i)} y={H - 8} textAnchor="middle" className="fill-muted-foreground text-[11px]">
              {label.length > 10 ? `${label.slice(0, 9)}…` : label}
            </text>
          ) : null,
        )}
        {hover !== null && spec.type === "line" && <line x1={cx(hover)} x2={cx(hover)} y1={PAD.top} y2={PAD.top + plotH} className="stroke-foreground/25" strokeWidth={1} />}
        {spec.type === "bar"
          ? spec.series.map((s, si) =>
              s.data.map((v, i) => {
                const x = cx(i) - (groups * (barW + 2)) / 2 + si * (barW + 2) + 1;
                const top = Math.min(y(v), y(0));
                const h = Math.max(1, Math.abs(y(v) - y(0)));
                return <rect key={`${si}-${i}`} x={x} y={top} width={barW} height={h} rx={Math.min(4, barW / 2)} className={cn(FILL[si], hover !== null && hover !== i && "opacity-50")} />;
              }),
            )
          : spec.series.map((s, si) => (
              <g key={si}>
                <polyline points={s.data.map((v, i) => `${cx(i)},${y(v)}`).join(" ")} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" className={STROKE[si]} />
                {(n <= 24 || hover !== null) &&
                  s.data.map((v, i) =>
                    n <= 24 || hover === i ? <circle key={i} cx={cx(i)} cy={y(v)} r={hover === i ? 4.5 : 3} strokeWidth={2} className={cn(FILL[si], "stroke-background")} /> : null,
                  )}
              </g>
            ))}
        {spec.labels.map((_, i) => (
          <rect key={i} x={PAD.left + band * i} y={PAD.top} width={band} height={plotH} fill="transparent" onPointerEnter={() => setHover(i)} onPointerDown={() => setHover(i)} />
        ))}
      </svg>
      {hover !== null && (
        <Tooltip x={cx(hover)} width={W}>
          <p className="font-medium">{spec.labels[hover]}</p>
          {spec.series.map((s, si) => (
            <p key={si} className="flex items-center gap-1.5">
              <span aria-hidden className={cn("size-2 rounded-sm", BG[si])} />
              {groups > 1 && <span className="text-muted-foreground">{name(s.name)}</span>}
              <span className="tabular-nums">{value(s.data[hover]!)}</span>
            </p>
          ))}
        </Tooltip>
      )}
    </div>
  );
}

/** A donut: slices with a thin gap, the share in the legend and on hover. */
function PieChart({ spec, value }: { spec: ChartSpec; value: (n: number) => string }) {
  const name = useNames();
  const format = useFormatter();
  const [hover, setHover] = useState<number | null>(null);
  const data = spec.series[0]!.data;
  const total = data.reduce((a, b) => a + b, 0);
  const R = 90;
  const r = 56;
  const C = 110;
  const starts = data.map((_, i) => -Math.PI / 2 + (data.slice(0, i).reduce((a, b) => a + b, 0) / total) * Math.PI * 2);
  const share = (v: number) => format.number(v / total, { style: "percent", maximumFractionDigits: 1 });
  const arcs = data.map((v, i) => {
    const a0 = starts[i]!;
    const a1 = a0 + (v / total) * Math.PI * 2;
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const p = (rad: number, a: number) => `${C + rad * Math.cos(a)},${C + rad * Math.sin(a)}`;
    // a full circle cannot be one arc: two halves
    const d =
      v === total
        ? `M${p(R, 0)}A${R},${R} 0 1 1 ${p(R, Math.PI)}A${R},${R} 0 1 1 ${p(R, 0)}M${p(r, 0)}A${r},${r} 0 1 0 ${p(r, Math.PI)}A${r},${r} 0 1 0 ${p(r, 0)}Z`
        : `M${p(R, a0)}A${R},${R} 0 ${large} 1 ${p(R, a1)}L${p(r, a1)}A${r},${r} 0 ${large} 0 ${p(r, a0)}Z`;
    return { d, i, v };
  });
  return (
    <div className="flex flex-col items-center gap-3 sm:flex-row sm:items-center sm:gap-6">
      <div className="relative w-44 shrink-0">
        <svg viewBox="0 0 220 220" className="block h-auto w-full" role="img" aria-label={spec.title || undefined} onPointerLeave={() => setHover(null)}>
          {arcs.map((a) =>
            a.v > 0 ? (
              <path
                key={a.i}
                d={a.d}
                fillRule="evenodd"
                strokeWidth={2}
                className={cn(FILL[a.i], "stroke-background", hover !== null && hover !== a.i && "opacity-50")}
                onPointerEnter={() => setHover(a.i)}
                onPointerDown={() => setHover(a.i)}
              />
            ) : null,
          )}
          <text x={C} y={C} textAnchor="middle" dy="0.32em" className="fill-foreground text-[15px] font-medium">
            {hover !== null ? share(data[hover]!) : value(total)}
          </text>
        </svg>
      </div>
      <ul className="flex min-w-0 flex-col gap-1 text-sm">
        {spec.labels.map((label, i) => (
          <li key={i} className={cn("flex items-center gap-2", hover !== null && hover !== i && "opacity-60")}>
            <span aria-hidden className={cn("size-2.5 shrink-0 rounded-sm", BG[i])} />
            <span className="min-w-0 truncate">{name(label)}</span>
            <span className="ml-auto pl-3 text-xs text-muted-foreground tabular-nums">
              {spec.unit === "%" ? value(data[i]!) : `${value(data[i]!)} · ${share(data[i]!)}`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function DataTable({ spec, value }: { spec: ChartSpec; value: (n: number) => string }) {
  const name = useNames();
  const t = useTranslations("chat.chart");
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm tabular-nums">
        <thead>
          <tr className="text-left text-muted-foreground">
            <th className="py-1 pr-4 font-medium">{t("label")}</th>
            {spec.series.map((s, si) => (
              <th key={si} className="py-1 pr-4 text-right font-medium">
                {spec.series.length > 1 || spec.type === "pie" ? name(s.name) || t("value") : t("value")}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {spec.labels.map((label, i) => (
            <tr key={i} className="border-t">
              <td className="py-1 pr-4">{name(label)}</td>
              {spec.series.map((s, si) => (
                <td key={si} className="py-1 pr-4 text-right">
                  {value(s.data[i]!)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ChartBlock({ spec }: { spec: ChartSpec }) {
  const t = useTranslations("chat.chart");
  const format = useFormatter();
  const name = useNames();
  const [table, setTable] = useState(false);
  const value = (n: number) => `${format.number(n, { maximumFractionDigits: 2 })}${spec.unit ? ` ${spec.unit}` : ""}`;
  return (
    <figure className="not-prose my-1 flex flex-col gap-3 rounded-xl border bg-card p-3 sm:p-4" data-testid="chat-chart" data-chart-type={spec.type}>
      <figcaption className="flex items-start justify-between gap-3">
        <span className="min-w-0 text-sm font-medium">{spec.title}</span>
        <button
          type="button"
          aria-pressed={table}
          onClick={() => setTable((v) => !v)}
          className="relative hit-area shrink-0 text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
        >
          {table ? t("showChart") : t("showTable")}
        </button>
      </figcaption>
      {table ? (
        <DataTable spec={spec} value={value} />
      ) : spec.type === "pie" ? (
        <PieChart spec={spec} value={value} />
      ) : (
        <>
          {spec.series.length > 1 && <Legend items={spec.series.map((s, i) => ({ name: name(s.name), color: i }))} />}
          <XYChart spec={spec} value={value} />
        </>
      )}
    </figure>
  );
}
