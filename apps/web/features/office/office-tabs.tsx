"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Building2, CalendarDays } from "@/components/icons";
import { cn } from "@/lib/utils";

const TABS = [
  { href: "/office/agents", label: "agentOfficeShort", icon: Building2 },
  { href: "/office/schedules", label: "schedules", icon: CalendarDays },
] as const;

/** The office's two halves: the agents at their desks and what they do on a schedule. */
export function OfficeTabs() {
  const t = useTranslations("nav");
  const pathname = usePathname();
  return (
    <nav aria-label={t("officeTabs")} className="mb-4 flex gap-1 border-b" data-testid="office-tabs">
      {TABS.map(({ href, label, icon: Icon }) => {
        const active = pathname === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "-mb-px inline-flex min-h-11 items-center gap-2 border-b-2 px-3 text-sm font-medium transition-colors",
              active ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="size-4" aria-hidden />
            {t(label)}
          </Link>
        );
      })}
    </nav>
  );
}
