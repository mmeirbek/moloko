import type { ReactNode } from "react";

import { ChevronRight } from "@/components/icons";

/**
 * A closed row that opens in place (no JavaScript: `<details>`). Settings keep what the owner
 * needs up front and the rest behind one of these (owner, 2026-12-20: «только главное»).
 */
export function Collapsed({ title, hint, testId, children }: { title: string; hint?: string; testId?: string; children: ReactNode }) {
  return (
    <details className="group" data-testid={testId}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 rounded-2xl bg-surface px-4 py-3 card-frame [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-90" aria-hidden />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="font-medium">{title}</span>
          {hint && <span className="text-sm text-muted-foreground">{hint}</span>}
        </span>
      </summary>
      <div className="mt-3 flex flex-col gap-4">{children}</div>
    </details>
  );
}
