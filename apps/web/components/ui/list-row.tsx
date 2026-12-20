import Link from "next/link";
import type { ReactNode } from "react";

import { ChevronRight } from "@/components/icons";
import { cn } from "@/lib/utils";

/**
 * One row of a `surface-list` that opens a page: an icon, a title, a quiet line under it, something
 * small at the end (a badge), and the chevron. The same height and padding in every list.
 */
export function ListRow({
  href,
  icon,
  title,
  hint,
  trailing,
  className,
  testId,
}: {
  href: string;
  icon?: ReactNode;
  title: ReactNode;
  hint?: ReactNode;
  trailing?: ReactNode;
  className?: string;
  testId?: string;
}) {
  return (
    <li>
      <Link
        href={href}
        className={cn("flex min-h-14 items-center gap-3 px-4 py-3 transition-colors hover:bg-accent focus-visible:bg-accent", className)}
        data-testid={testId}
      >
        {icon}
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate font-medium">{title}</span>
          {hint && <span className="text-sm text-muted-foreground">{hint}</span>}
        </span>
        {trailing}
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
    </li>
  );
}

/** The tinted square an icon sits in at the start of a row (settings, the agents). */
export function RowIcon({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-[0.625rem] bg-sky/12 text-sky [&_svg]:size-5", className)} aria-hidden>
      {children}
    </span>
  );
}
