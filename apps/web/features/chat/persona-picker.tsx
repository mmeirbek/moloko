"use client";

import type { PersonaOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";

import { ChevronDown } from "@/components/icons";
import { cn } from "@/lib/utils";

import { personaName } from "./persona-name";

/** The chat's role (Sprint 13), a quiet pill next to the model picker. "" = no role. */
export function PersonaPicker({
  personas,
  value,
  onChange,
  className,
}: {
  personas: PersonaOut[];
  value: string | null;
  onChange: (id: string | null) => void;
  className?: string;
}) {
  const t = useTranslations("personas");
  const tBuiltin = useTranslations("personas.builtin");
  return (
    <span className={cn("relative inline-flex min-w-0 items-center", className)}>
      <select
        aria-label={t("pick")}
        title={t("pick")}
        className="h-9 max-w-40 min-w-0 cursor-pointer appearance-none truncate bg-transparent pr-7 pl-3 text-xs text-muted-foreground transition-colors outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value || null)}
        data-testid="persona-picker"
      >
        <option value="">{t("none")}</option>
        {personas.map((p) => (
          <option key={p.id} value={p.id}>
            {personaName(p, (key) => tBuiltin(key as Parameters<typeof tBuiltin>[0]))}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-2.5 size-3.5 text-muted-foreground" aria-hidden />
    </span>
  );
}
