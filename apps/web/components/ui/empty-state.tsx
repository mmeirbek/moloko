import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * "Nothing here yet", the same on every page: what goes here, a hint, and the one action to take
 * (no pictures). A dashed hairline box where a list would be; `bare` drops the box (inside a
 * card or a panel that already has one).
 */
export function EmptyState({
  title,
  hint,
  action,
  bare = false,
  className,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
  bare?: boolean;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center gap-1.5 px-6 text-center",
        bare ? "py-6" : "rounded-2xl border border-dashed border-hairline py-10",
        className,
      )}
      data-testid="empty-state"
    >
      <p className="max-w-sm text-base font-medium text-balance">{title}</p>
      {hint && <p className="max-w-sm text-sm text-pretty text-muted-foreground">{hint}</p>}
      {action && <div className="mt-2.5 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}
