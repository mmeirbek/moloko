"use client";

import type { PersonaOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";

import { ChevronDown } from "@/components/icons";
import { cn } from "@/lib/utils";

/** The chat's role (Sprint 13), a quiet pill next to the model picker. "" = no role. */
export function PersonaPicker({
  personas,
  value,
  onChange,
  className,
  wide = false,
}: {
  personas: PersonaOut[];
  value: string | null;
  onChange: (id: string | null) => void;
  className?: string;
  /** Full width (the phone's «+» sheet). */
  wide?: boolean;
}) {
  const t = useTranslations("personas");
  return (
    <span className={cn("relative inline-flex min-w-0 items-center", className)}>
      <select
        aria-label={t("pick")}
        title={t("pick")}
        className={cn(
          "min-w-0 cursor-pointer appearance-none truncate bg-transparent pr-7 pl-3 transition-colors outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
          wide ? "h-11 w-full rounded-lg text-sm text-foreground pixel-frame" : "h-9 max-w-40 text-xs text-muted-foreground",
        )}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value || null)}
        data-testid="persona-picker"
      >
        <option value="">{t("none")}</option>
        {personas.map((p) => (
          <option key={p.id} value={p.id}>
            {p.emoji ? `${p.emoji} ${p.name}` : p.name}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-2.5 size-3.5 text-muted-foreground" aria-hidden />
    </span>
  );
}
