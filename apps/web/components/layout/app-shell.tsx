"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { LogOut, Menu, PanelLeftClose, PanelLeftOpen, SquarePen, WifiOff, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { ConfirmProvider } from "@/components/ui/confirm";
import { Dialog } from "@/components/ui/dialog";
import { AgentsChip } from "@/features/agent-activity/agents-chip";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { Notifier } from "@/features/notifications/notifier";
import { RegisterServiceWorker } from "@/features/notifications/register-sw";
import { ThemeToggle } from "@/features/preferences/theme-toggle";
import { TimeZoneSync } from "@/features/settings/time-zone-sync";
import { usePendingApprovalCount } from "@/features/approvals/approvals-badge";
import { WorkList } from "@/features/work/work-list";
import { authKeys, getMe, logout } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { ConnectionDot, RealtimeProvider } from "@/lib/realtime/provider";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

import { MilkGlass } from "./milk-glass";
import { isActive, PHONE_TABS, SEARCH, SETTINGS, type NavItem } from "./nav-items";
import { CountBadge, PlaceLink, PlacesNav } from "./places-nav";
import { setCollapsed, useSidebarCollapsed } from "./use-sidebar";
import { SidebarResizer } from "./sidebar-resizer";
import { shortcutTarget } from "./shortcuts";
import { useKeyboard } from "./use-keyboard";

export function AppShell({ children }: { children: ReactNode }) {
  const t = useTranslations();
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const toMessage = useErrorMessage();
  const [drawer, setDrawer] = useState(false);
  const status = useRealtimeStore((s) => s.status);
  useKeyboard();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = shortcutTarget(e);
      if (!target) return;
      e.preventDefault();
      router.push(target);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router]);

  // The backend decides whether we are signed in; the UI only reflects it.
  const me = useQuery({ queryKey: authKeys.me, queryFn: ({ signal }) => getMe(signal) });

  useEffect(() => {
    if (me.error instanceof ApiError && me.error.isUnauthenticated) {
      router.replace(`/login?next=${encodeURIComponent(pathname + window.location.search)}`);
    }
  }, [me.error, pathname, router]);

  const signOut = useMutation({
    mutationFn: logout,
    onSettled: () => {
      queryClient.clear();
      router.replace("/login");
    },
  });

  if (me.isPending || (me.error instanceof ApiError && me.error.isUnauthenticated)) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-3 text-sm text-muted-foreground">
        <MilkGlass size={64} className="text-foreground" />
        <span>{t("common.loading")}</span>
      </div>
    );
  }

  // Only when we never got the account: a failed background refetch keeps the page (and its unsaved input).
  if (!me.data) {
    const { message, errorId } = toMessage(me.error);
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-3 px-4 text-center">
        <p role="alert">{message}</p>
        {errorId && <p className="font-mono text-xs text-muted-foreground">{errorId}</p>}
        <Button variant="outline" onClick={() => me.refetch()}>
          {t("common.retry")}
        </Button>
      </div>
    );
  }

  const user = me.data.user;
  const displayName = user.display_name || user.username;
  const signOutButton = (
    <Button
      variant="ghost"
      size="icon"
      onClick={() => signOut.mutate()}
      disabled={signOut.isPending}
      aria-label={t("auth.logout")}
      title={t("auth.logout")}
    >
      <LogOut />
    </Button>
  );

  return (
    <RealtimeProvider>
    <ConfirmProvider>
    <a
      href="#main"
      className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
    >
      {t("nav.skipToContent")}
    </a>
    <div className="flex min-h-dvh">
      {/* Desktop / tablet sidebar, a glass pane floating over the colour field: the owner drags its
          edge to resize it, or folds it into an icon rail. */}
      <aside
        id="app-sidebar"
        aria-label={t("nav.sidebar")}
        className="sticky top-2 my-2 ml-2 hidden h-[calc(100dvh-1rem)] w-(--sidebar-width) shrink-0 flex-col rounded-3xl glass-pane md:flex sidebar-collapsed:w-16"
      >
        <div className="flex h-16 shrink-0 items-center justify-between gap-2 px-3 sidebar-collapsed:justify-center sidebar-collapsed:px-0">
          <Link href="/chat" aria-label="moloko" className="min-w-0 sidebar-collapsed:hidden">
            <Logo />
          </Link>
          <SidebarToggle />
        </div>
        <div className="flex shrink-0 flex-col gap-0.5 px-2 pb-2 sidebar-collapsed:items-center">
          <Button asChild className="mb-1 w-full justify-start gap-2.5 px-3.5 sidebar-collapsed:size-10 sidebar-collapsed:justify-center sidebar-collapsed:p-0">
            <Link href="/chat/new" data-testid="new-chat-sidebar" title={`${t("work.new")} · ⌘⇧O / Ctrl+Shift+O`}>
              <SquarePen />
              <span className="sidebar-collapsed:sr-only">{t("work.new")}</span>
            </Link>
          </Button>
          <PlaceLink item={SEARCH} title={`${t("work.search")} · ⌘K / Ctrl+K`} active={isActive(pathname, SEARCH.href)} rail />
        </div>
        {/* The places, then the owner's work, like ChatGPT's sidebar: they scroll together, so a
            short screen still reaches everything. */}
        <div className="mx-2 flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto border-t border-(--glass-line) pt-2 pb-2 sidebar-collapsed:mx-0 sidebar-collapsed:items-center">
          <PlacesNav pathname={pathname} testId="sidebar-sections" rail />
          <WorkList className="border-t border-(--glass-line) pt-3 sidebar-collapsed:hidden" />
        </div>
        <div className="mx-2 shrink-0 border-t border-(--glass-line) pt-2 sidebar-collapsed:mx-0 sidebar-collapsed:flex sidebar-collapsed:justify-center">
          <PlaceLink item={SETTINGS} active={isActive(pathname, SETTINGS.href)} testId="sidebar-settings" rail />
        </div>
        {/* Who is signed in and the live connection in one line; theme and sign-out next to it. */}
        <div
          className="mx-2 flex shrink-0 items-center gap-1 py-2 pl-2 sidebar-collapsed:flex-col sidebar-collapsed:mx-0 sidebar-collapsed:px-2"
          data-testid="sidebar-account"
        >
          <p
            className="flex min-w-0 flex-1 items-center gap-2 text-sm sidebar-collapsed:flex-none"
            title={`${t("auth.signedInAs", { name: displayName })} · ${t(`realtime.${status}`)}`}
            role="status"
          >
            <ConnectionDot className="shrink-0" />
            <span className="truncate font-medium sidebar-collapsed:sr-only">{displayName}</span>
            <span className="sr-only">
              {t("auth.signedInAs", { name: displayName })} · {t(`realtime.${status}`)}
            </span>
          </p>
          <div className="flex shrink-0 items-center sidebar-collapsed:flex-col">
            <ThemeToggle />
            {signOutButton}
          </div>
        </div>
        <SidebarResizer controls="app-sidebar" />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Phone top bar: the menu (the left bar as a drawer), the brand, (the agents chip, below). */}
        <header className="sticky top-0 z-10 flex h-[calc(3.5rem+env(safe-area-inset-top))] items-center gap-1 glass pt-[env(safe-area-inset-top)] pr-[max(1rem,env(safe-area-inset-right))] pl-[max(0.5rem,env(safe-area-inset-left))] md:hidden">
          <MenuButton open={drawer} onOpen={() => setDrawer(true)} />
          <Link href="/chat" aria-label="moloko">
            <Logo size="sm" />
          </Link>
        </header>

        {/* The agents chip, one for every width: on a phone at the right of the top bar, on a
            desktop in the top right corner, over the page's top padding. */}
        <div className="fixed top-[calc(env(safe-area-inset-top)+0.625rem)] right-[max(1rem,env(safe-area-inset-right))] z-20 md:top-3 md:right-6">
          <AgentsChip />
        </div>

        <ConnectionBanner />

        <main
          id="main"
          tabIndex={-1}
          className="flex-1 pt-6 pb-[calc(6rem+env(safe-area-inset-bottom))] outline-none max-md:pr-[max(1rem,env(safe-area-inset-right))] max-md:pl-[max(1rem,env(safe-area-inset-left))] max-md:keyboard-open:pb-4 md:px-8 md:pt-16 md:pb-8"
        >
          {children}
        </main>

        {/* Phone bar, one-handed, a glass capsule floating over the page (owner, 2026-12-20):
            a new chat, the schedule, search. Everything else is in the menu's drawer. */}
        <nav
          aria-label={t("nav.tabs")}
          className="fixed bottom-[calc(env(safe-area-inset-bottom)+0.5rem)] left-[max(0.75rem,env(safe-area-inset-left))] right-[max(0.75rem,env(safe-area-inset-right))] z-10 mx-auto grid max-w-md grid-cols-3 rounded-full glass md:hidden keyboard-open:hidden"
          data-testid="phone-tabs"
        >
          <Link
            href="/chat/new"
            data-testid="new-work"
            aria-current={pathname === "/chat/new" ? "page" : undefined}
            className={cn(TAB, pathname === "/chat/new" ? "text-sky" : "text-muted-foreground")}
          >
            <SquarePen className="size-5" aria-hidden />
            <span>{t("work.new")}</span>
          </Link>
          {PHONE_TABS.map((item) => (
            <TabLink key={item.href} item={item} active={isActive(pathname, item.href)} />
          ))}
        </nav>
      </div>
    </div>
    <Dialog open={drawer} onClose={() => setDrawer(false)} variant="drawer" labelledBy="drawer-title" data-testid="drawer">
      <div className="flex h-full flex-col">
        <div className="flex shrink-0 items-center justify-between gap-2 px-3 pt-3 pb-2">
          <p id="drawer-title" className="sr-only">
            {t("nav.sidebar")}
          </p>
          <Link href="/chat" onClick={() => setDrawer(false)} aria-label="moloko">
            <Logo size="sm" />
          </Link>
          <div className="flex items-center gap-1">
            <ConnectionStatus />
            <Button variant="ghost" size="icon" onClick={() => setDrawer(false)} aria-label={t("common.close")} data-testid="drawer-close">
              <X />
            </Button>
          </div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-3 pb-3">
          <Button asChild className="w-full justify-start gap-2.5 px-3.5">
            <Link href="/chat/new" onClick={() => setDrawer(false)} data-testid="drawer-new">
              <SquarePen /> {t("work.new")}
            </Link>
          </Button>
          <PlacesNav pathname={pathname} onNavigate={() => setDrawer(false)} testId="drawer-places" />
          <PlaceLink item={SETTINGS} active={isActive(pathname, SETTINGS.href)} onNavigate={() => setDrawer(false)} testId="drawer-settings" />
          <WorkList onNavigate={() => setDrawer(false)} className="border-t border-(--glass-line) pt-3" />
        </div>
        <div className="flex shrink-0 items-center gap-1 border-t border-(--glass-line) px-3 py-2">
          <span className="min-w-0 flex-1 truncate text-sm font-medium">{displayName}</span>
          <ThemeToggle />
          {signOutButton}
        </div>
      </div>
    </Dialog>
    <Notifier />
    <RegisterServiceWorker />
    <TimeZoneSync />
    </ConfirmProvider>
    </RealtimeProvider>
  );
}

const TAB = "flex min-h-14 flex-col items-center justify-end gap-1 px-1 py-1.5 text-[0.6875rem] leading-tight font-medium";

function SidebarToggle() {
  const t = useTranslations("nav");
  const collapsed = useSidebarCollapsed();
  const label = collapsed ? t("expand") : t("collapse");
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={label}
      title={label}
      aria-expanded={!collapsed}
      aria-controls="app-sidebar"
      onClick={() => setCollapsed(!collapsed)}
      data-testid="sidebar-toggle"
    >
      {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
    </Button>
  );
}

function TabLink({ item, active }: { item: NavItem; active: boolean }) {
  const t = useTranslations("nav");
  const Icon = item.icon;
  return (
    <Link href={item.href} aria-current={active ? "page" : undefined} className={cn(TAB, active ? "text-sky" : "text-muted-foreground")}>
      <Icon className="size-5" aria-hidden />
      <span className="line-clamp-1 text-center">{t(item.labelKey)}</span>
    </Link>
  );
}

/** Opens the left bar as a drawer; the number says how many approvals wait for the owner. */
function MenuButton({ open, onOpen }: { open: boolean; onOpen: () => void }) {
  const t = useTranslations("nav");
  const pending = usePendingApprovalCount();
  return (
    <Button
      variant="ghost"
      size="icon"
      onClick={onOpen}
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-label={t("menu")}
      title={t("menu")}
      data-testid="menu-open"
    >
      <Menu />
      {pending > 0 && <CountBadge count={pending} className="absolute -top-0.5 -right-0.5" />}
    </Button>
  );
}

function ConnectionStatus() {
  const t = useTranslations("realtime");
  const status = useRealtimeStore((s) => s.status);
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground" role="status" title={t(status)}>
      <ConnectionDot />
      <span>{t(status)}</span>
    </span>
  );
}

/**
 * Says in words when the live connection is down, so a stale screen is never a mystery.
 * Waits a few seconds first: every page load and phone wake-up briefly reconnects.
 */
function ConnectionBanner() {
  const t = useTranslations("realtime");
  const status = useRealtimeStore((s) => s.status);
  const [lasting, setLasting] = useState<typeof status | null>(null); // a status that has lasted 4 s
  useEffect(() => {
    if (status === "online") return;
    const timer = setTimeout(() => setLasting(status), 4000);
    return () => clearTimeout(timer);
  }, [status]);
  if (status === "online" || lasting !== status) return null;
  return (
    <div
      role="status"
      className="flex items-center gap-2 border-b border-amber-400/40 bg-amber-400/15 px-4 py-2 text-sm text-amber-900 md:px-8 dark:text-amber-100"
    >
      <WifiOff className="size-4 shrink-0" aria-hidden />
      <span>{t("banner")}</span>
    </div>
  );
}
