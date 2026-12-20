"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";

import { usePendingApprovalCount } from "@/features/approvals/approvals-badge";
import { cn } from "@/lib/utils";

import { APPROVALS, isActive, PLACES, type NavItem } from "./nav-items";

/** The left bar's places: the desktop sidebar and the phone's drawer show the same list. */
export function PlacesNav({
  pathname,
  onNavigate,
  testId,
  rail = false,
}: {
  pathname: string;
  onNavigate?: () => void;
  testId: string;
  /** The desktop sidebar folds into an icon rail; the phone's drawer never does. */
  rail?: boolean;
}) {
  const t = useTranslations("nav");
  const pending = usePendingApprovalCount();
  return (
    <nav aria-label={t("label")} className={cn("flex flex-col gap-0.5", rail && "sidebar-collapsed:items-center")} data-testid={testId}>
      {PLACES.map((item) => (
        <PlaceLink
          key={item.href}
          item={item}
          active={isActive(pathname, item.href)}
          onNavigate={onNavigate}
          count={item === APPROVALS ? pending : 0}
          rail={rail}
        />
      ))}
    </nav>
  );
}

export function PlaceLink({
  item,
  active,
  onNavigate,
  count = 0,
  title,
  testId,
  rail = false,
}: {
  item: NavItem;
  active: boolean;
  onNavigate?: () => void;
  count?: number;
  title?: string;
  testId?: string;
  rail?: boolean;
}) {
  const t = useTranslations("nav");
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      title={title ?? `${t(item.labelKey)} — ${t(`hints.${item.labelKey}`)}`}
      data-testid={testId}
      className={cn(
        "relative flex h-8 w-full items-center gap-2.5 rounded-xl px-3 text-sm font-medium transition-colors pointer-coarse:h-11",
        rail && "sidebar-collapsed:size-10 sidebar-collapsed:justify-center sidebar-collapsed:p-0",
        active ? "bg-accent text-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground",
      )}
    >
      <Icon className="size-4 shrink-0" />
      <span className={cn("flex-1 truncate", rail && "sidebar-collapsed:sr-only")}>{t(item.labelKey)}</span>
      {count > 0 && <CountBadge count={count} className={cn(rail && "sidebar-collapsed:absolute sidebar-collapsed:-top-0.5 sidebar-collapsed:-right-0.5")} />}
    </Link>
  );
}

/** How many approvals wait for the owner: on the place, on the folded rail and on the phone's menu button. */
export function CountBadge({ count, className }: { count: number; className?: string }) {
  const t = useTranslations("nav");
  return (
    <span
      className={cn("min-w-4 shrink-0 rounded-full bg-amber-400 px-1 text-center text-xs leading-4 font-semibold text-amber-950 tabular-nums", className)}
      data-testid="approvals-count"
    >
      {count}
      <span className="sr-only"> — {t("pendingCount", { count })}</span>
    </span>
  );
}
