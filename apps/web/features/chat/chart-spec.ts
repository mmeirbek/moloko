/**
 * A ```chart block in a model's answer: a small JSON spec drawn as a chart (bar, line, pie).
 * Model output is untrusted: anything that does not fit the shape below is rejected and the
 * block stays a code block. Pure: tested.
 */

export type ChartType = "bar" | "line" | "pie";

export interface ChartSeries {
  name: string;
  data: number[];
}

export interface ChartSpec {
  type: ChartType;
  title: string;
  labels: string[];
  series: ChartSeries[];
  unit: string;
}

/** Categorical colours never cycle: past this many series (or pie slices) the rest is «Other». */
export const MAX_SERIES = 8;
const MAX_POINTS = 200;
const MAX_TEXT = 80;

const text = (v: unknown, max = MAX_TEXT): string => (typeof v === "string" || typeof v === "number" ? String(v).trim().slice(0, max) : "");

function number(v: unknown): number | null {
  const n = typeof v === "string" && v.trim() !== "" ? Number(v) : v;
  return typeof n === "number" && Number.isFinite(n) ? n : null;
}

/** `{"type": "bar", "labels": [...], "series": [{"name", "data"}]}`, or the short forms
 *  `"data": [...]` (one series) and `"data": {"label": value}`. Null when it is not a chart. */
export function parseChart(source: string): ChartSpec | null {
  let raw: unknown;
  try {
    raw = JSON.parse(source);
  } catch {
    return null;
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const r = raw as Record<string, unknown>;
  const type = r.type === "line" || r.type === "pie" || r.type === "bar" ? r.type : r.type === undefined ? "bar" : null;
  if (!type) return null;

  let labels = Array.isArray(r.labels) ? r.labels.map((l) => text(l)) : [];
  let rawSeries: unknown[];
  if (Array.isArray(r.series)) rawSeries = r.series;
  else if (Array.isArray(r.data)) rawSeries = [{ name: text(r.name) || text(r.title), data: r.data }];
  else if (r.data && typeof r.data === "object") {
    const entries = Object.entries(r.data as Record<string, unknown>);
    labels = entries.map(([k]) => text(k));
    rawSeries = [{ name: text(r.name) || text(r.title), data: entries.map(([, v]) => v) }];
  } else return null;

  const series: ChartSeries[] = [];
  for (const s of rawSeries) {
    if (!s || typeof s !== "object") return null;
    const o = s as Record<string, unknown>;
    if (!Array.isArray(o.data)) return null;
    const data = o.data.slice(0, MAX_POINTS).map(number);
    if (data.some((d) => d === null)) return null;
    series.push({ name: text(o.name) || `${series.length + 1}`, data: data as number[] });
  }
  if (series.length === 0) return null;
  const points = Math.max(...series.map((s) => s.data.length));
  if (points === 0) return null;
  labels = Array.from({ length: points }, (_, i) => labels[i] || String(i + 1));
  for (const s of series) while (s.data.length < points) s.data.push(0);

  const spec: ChartSpec = { type, title: text(r.title, 120), labels, series, unit: text(r.unit, 12) };
  return type === "pie" ? toPie(spec) : foldSeries(spec);
}

/** A pie draws one series: its slices are the labels; negative values cannot be a slice. */
function toPie(spec: ChartSpec): ChartSpec | null {
  const values = spec.series[0]!.data;
  if (values.some((v) => v < 0) || values.every((v) => v === 0)) return null;
  let labels = spec.labels;
  let data = values;
  if (labels.length > MAX_SERIES) {
    const order = data.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0]);
    const keep = order.slice(0, MAX_SERIES - 1).map(([, i]) => i).sort((a, b) => a - b);
    const rest = order.slice(MAX_SERIES - 1).reduce((sum, [v]) => sum + v, 0);
    labels = [...keep.map((i) => spec.labels[i]!), OTHER];
    data = [...keep.map((i) => values[i]!), rest];
  }
  return { ...spec, labels, series: [{ name: spec.series[0]!.name, data }] };
}

/** Marks the «Other» slice/series; the component shows it in the owner's language. */
export const OTHER = "\u0000other";

function foldSeries(spec: ChartSpec): ChartSpec {
  if (spec.series.length <= MAX_SERIES) return spec;
  const kept = spec.series.slice(0, MAX_SERIES - 1);
  const rest = spec.series.slice(MAX_SERIES - 1);
  const other = { name: OTHER, data: spec.labels.map((_, i) => rest.reduce((sum, s) => sum + (s.data[i] ?? 0), 0)) };
  return { ...spec, series: [...kept, other] };
}

/** A round axis: from min (0 unless data goes below) to a «nice» max, with its ticks. */
export function niceScale(values: number[], ticks = 4): { min: number; max: number; step: number } {
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  const span = hi - lo || 1;
  const rough = span / ticks;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * power >= rough) ?? 10) * power;
  return { min: Math.floor(lo / step) * step, max: Math.ceil(hi / step) * step || step, step };
}

/** 1234567 → «1.2M», 0.5 → «0.5»: short tick labels. */
export function shortNumber(n: number): string {
  const abs = Math.abs(n);
  const fmt = (v: number, s: string) => `${Number(v.toFixed(1))}${s}`;
  if (abs >= 1e9) return fmt(n / 1e9, "B");
  if (abs >= 1e6) return fmt(n / 1e6, "M");
  if (abs >= 1e4) return fmt(n / 1e3, "k");
  return String(Number(n.toFixed(2)));
}
