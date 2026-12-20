import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** "Nothing here yet": a title, an optional hint and an optional action. */
export function EmptyState({
  title,
  hint,
  action,
  className,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn("flex flex-col items-center gap-2 px-4 py-8 text-center", className)}
      data-testid="empty-state"
    >
      <p className="max-w-sm text-base font-medium">{title}</p>
      {hint && <p className="max-w-sm text-sm text-muted-foreground">{hint}</p>}
      {action}
    </div>
  );
}
