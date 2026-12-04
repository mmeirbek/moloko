"use client";

import type { PlannerNote, PlannerNoteIn } from "@moloko/shared-types";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import {
  Annoyed,
  Battery,
  BatteryFull,
  BatteryLow,
  BatteryMedium,
  Frown,
  Laugh,
  Meh,
  Smile,
  Zap,
  type IconComponent,
} from "@/components/icons";
import { cn } from "@/lib/utils";

const ENERGY: IconComponent[] = [Battery, BatteryLow, BatteryMedium, BatteryFull, Zap];
const MOOD: IconComponent[] = [Frown, Annoyed, Meh, Smile, Laugh];
const SCALE = [1, 2, 3, 4, 5] as const;

function Scale({
  label,
  icons,
  value,
  names,
  onChange,
}: {
  label: string;
  icons: IconComponent[];
  value: number | null | undefined;
  names: string[];
  onChange: (v: number | null) => void;
}) {
  const id = useId();
  const t = useTranslations("planner");
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span id={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </span>
      <div role="radiogroup" aria-labelledby={id} className="grid grid-cols-5 gap-1">
        {icons.map((Icon, i) => {
          const n = i + 1;
          const on = value === n;
          return (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={on}
              aria-label={t("scaleN", { n, name: names[i] ?? "" })}
              title={names[i]}
              onClick={() => onChange(on ? null : n)}
              className={cn(
                "flex h-11 items-center justify-center rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring",
                on ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground hover:bg-accent hover:text-foreground",
              )}
            >
              <Icon className="size-5" />
            </button>
          );
        })}
      </div>
      {/* The chosen point in words, under its icon; the ends of the scale otherwise. */}
      <div className="grid grid-cols-5 gap-1 text-[11px] leading-tight text-muted-foreground" aria-hidden>
        {SCALE.map((n, i) => (
          <span key={n} className={cn("text-center", value === n && "font-medium text-foreground")}>
            {value ? (value === n ? names[i] : "") : i === 0 || i === 4 ? names[i] : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

/** "How are you": energy and mood, 1–5, one tap (tap again to clear). */
export function CheckIn({ note, onSave }: { note: PlannerNote; onSave: (body: PlannerNoteIn) => void }) {
  const t = useTranslations("planner");
  return (
    <section aria-labelledby="planner-checkin" className="flex flex-col gap-2">
      <h2 id="planner-checkin" className="text-sm font-semibold">
        {t("checkIn")}
      </h2>
      <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2">
        <Scale label={t("energy")} icons={ENERGY} value={note.energy} names={SCALE.map((n) => t(`energyN.${n}`))} onChange={(v) => onSave({ energy: v })} />
        <Scale label={t("mood")} icons={MOOD} value={note.mood} names={SCALE.map((n) => t(`moodN.${n}`))} onChange={(v) => onSave({ mood: v })} />
      </div>
    </section>
  );
}

/** The morning plan or the evening review: saved when the field loses focus (the caller keys it
 * by the saved value, so a change from the chat shows up). */
export function NoteField({
  kind,
  value,
  onSave,
}: {
  kind: "plan" | "review";
  value: string;
  onSave: (body: PlannerNoteIn) => void;
}) {
  const t = useTranslations("planner");
  const id = useId();
  const [text, setText] = useState(value);
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {kind === "plan" ? t("planTitle") : t("reviewTitle")}
      </label>
      <textarea
        id={id}
        value={text}
        maxLength={5000}
        rows={text ? 3 : 2}
        placeholder={kind === "plan" ? t("planPlaceholder") : t("reviewPlaceholder")}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => text.trim() !== value && onSave({ [kind]: text })}
        className="w-full resize-y rounded-xl bg-card px-3 py-2.5 text-base pixel-frame placeholder:text-muted-foreground focus-visible:outline-none focus-visible:[--frame-color:var(--color-ring)] sm:text-sm"
      />
    </div>
  );
}
