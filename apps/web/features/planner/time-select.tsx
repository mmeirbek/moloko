"use client";

import { useLocale, useTranslations } from "next-intl";

import { cn } from "@/lib/utils";

import { hm } from "./time";

const FIELD =
  "h-11 rounded-lg bg-card px-2 text-base tabular-nums pixel-frame focus-visible:outline-none focus-visible:[--frame-color:var(--color-ring)] disabled:opacity-50 sm:text-sm";

/** Hour and minute as two selects, in the app's language (24-hour in Russian, AM/PM in English)
 * — a native <input type="time"> follows the browser's locale instead. Value: "HH:MM". */
export function TimeSelect({
  value,
  onChange,
  step = 5,
  label,
  disabled,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  step?: number;
  label: string;
  disabled?: boolean;
  className?: string;
}) {
  const locale = useLocale();
  const t = useTranslations("planner");
  const [h = 0, m = 0] = value.split(":").map(Number);
  const hourLabel = (hour: number) =>
    new Intl.DateTimeFormat(locale, { hour: "numeric", timeZone: "UTC" }).format(new Date(Date.UTC(2026, 0, 1, hour)));
  const minutes = Array.from({ length: 60 / step }, (_, i) => i * step);
  if (!minutes.includes(m)) minutes.push(m);
  minutes.sort((a, b) => a - b);
  const set = (hour: number, minute: number) => onChange(hm(hour * 60 + minute));
  return (
    <span role="group" aria-label={label} className={cn("flex items-center gap-1", className)}>
      <select
        aria-label={t("hourOf", { what: label })}
        value={h}
        disabled={disabled}
        onChange={(e) => set(Number(e.target.value), m)}
        className={FIELD}
      >
        {Array.from({ length: 24 }, (_, hour) => (
          <option key={hour} value={hour}>
            {locale.startsWith("en") ? hourLabel(hour) : String(hour).padStart(2, "0")}
          </option>
        ))}
      </select>
      <span aria-hidden className="text-muted-foreground">
        :
      </span>
      <select
        aria-label={t("minuteOf", { what: label })}
        value={m}
        disabled={disabled}
        onChange={(e) => set(h, Number(e.target.value))}
        className={FIELD}
      >
        {minutes.map((minute) => (
          <option key={minute} value={minute}>
            {String(minute).padStart(2, "0")}
          </option>
        ))}
      </select>
    </span>
  );
}
