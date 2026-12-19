import { useTranslations } from "next-intl";

import { cn } from "@/lib/utils";

/** A thin bar that fills with `percent` (0–100). */
export function ProgressBar({ percent, label, className }: { percent: number; label?: string; className?: string }) {
  const t = useTranslations("common");
  const value = Math.max(0, Math.min(100, Math.round(percent)));
  return (
    <span
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value}
      aria-label={label ?? t("progress", { percent: value })}
      className={cn("inline-block h-1.5 w-12 shrink-0 overflow-hidden rounded-full bg-muted", className)}
      data-testid="progress-bar"
    >
      <span className="block h-full rounded-full bg-primary" style={{ width: `${value}%` }} />
    </span>
  );
}
