import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * A page's one centred column, so nothing hugs the left edge of a wide screen and the title does
 * not jump between pages. Two widths only: `reading` (lists, forms, settings) and `wide` (grids of
 * cards, boards, charts). The chat uses the whole width and does not use this.
 */
export function Page({ children, width = "reading", className }: { children: ReactNode; width?: "reading" | "wide"; className?: string }) {
  return (
    <div className={cn("mx-auto w-full", width === "wide" ? "max-w-5xl" : "max-w-3xl", className)} data-testid="page">
      {children}
    </div>
  );
}
