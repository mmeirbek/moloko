"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { Folders, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Search, Settings, SquarePen, WifiOff, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { ConfirmProvider } from "@/components/ui/confirm";
import { Dialog } from "@/components/ui/dialog";
import { AgentsChip } from "@/features/agent-activity/agents-chip";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { PixelCow } from "@/features/mascot/pixel-cow";
import { Notifier } from "@/features/notifications/notifier";
import { MilkGlass } from "@/features/mascot/milk-glass";
import { RegisterServiceWorker } from "@/features/notifications/register-sw";
import { ThemeToggle } from "@/features/preferences/theme-toggle";
import { ProjectsDialog } from "@/features/projects/projects-dialog";
import { TimeZoneSync } from "@/features/settings/time-zone-sync";
import { useWaitingCount, WorkList } from "@/features/work/work-list";
import { authKeys, getMe, logout } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { ConnectionDot, RealtimeProvider } from "@/lib/realtime/provider";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

import { AGENTS, SEARCH, SECTIONS, SIDEBAR_SECTIONS, type NavItem } from "./nav-items";
import { setCollapsed, useSidebarCollapsed } from "./use-sidebar";
import { SidebarResizer } from "./sidebar-resizer";
import { shortcutTarget } from "./shortcuts";
import { useKeyboard } from "./use-keyboard";

function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({ children }: { children: ReactNode }) {
  const t = useTranslations();
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const toMessage = useErrorMessage();
  const [work, setWork] = useState(false);
  const [projects, setProjects] = useState(false);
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
          <SidebarLink
            item={SEARCH}
            title={`${t("work.search")} · ⌘K / Ctrl+K`}
            active={isActive(pathname, SEARCH.href)}
          />
          {/* «Проекты» (#128): moloko's own folders of chats and tasks, in a window. */}
          <button
            type="button"
            onClick={() => setProjects(true)}
            title={t("work.projectsHint")}
            aria-haspopup="dialog"
            className="flex h-9 items-center gap-2.5 rounded-xl px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground sidebar-collapsed:size-10 sidebar-collapsed:justify-center sidebar-collapsed:p-0"
            data-testid="projects-open"
          >
            <Folders className="size-4 shrink-0" />
            <span className="flex-1 truncate text-left sidebar-collapsed:sr-only">{t("work.projects")}</span>
          </button>
          {/* The places, right under «Новое» and «Поиск» (owner, 2026-12-04); the work list below them. */}
          <nav aria-label={t("nav.label")} className="contents" data-testid="sidebar-sections">
            {SIDEBAR_SECTIONS.map((item) => (
              <SidebarLink key={item.href} item={item} active={isActive(pathname, item.match ?? item.href)} />
            ))}
          </nav>
        </div>
        {/* The owner's work, like Claude's sidebar: what waits for them, what runs, recent chats and tasks. */}
        <div className="mx-2 flex min-h-0 flex-1 flex-col overflow-y-auto border-t border-(--glass-line) pt-3 pb-2 sidebar-collapsed:hidden">
          <WorkList />
        </div>
        <div className="hidden flex-1 sidebar-collapsed:block" />
        {/* Who is signed in and the live connection in one line; settings, theme and sign-out next to it. */}
        <div
          className="mx-2 flex shrink-0 items-center gap-1 border-t border-(--glass-line) py-2 pl-2 sidebar-collapsed:flex-col sidebar-collapsed:mx-0 sidebar-collapsed:px-2"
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
            <SettingsButton active={isActive(pathname, "/settings")} />
            <ThemeToggle />
            {signOutButton}
          </div>
        </div>
        <SidebarResizer controls="app-sidebar" />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Phone top bar: brand, (the agents chip, below), search. Everything else lives under «Работа». */}
        <header className="sticky top-0 z-10 flex h-[calc(3.5rem+env(safe-area-inset-top))] items-center justify-between gap-2 glass pt-[env(safe-area-inset-top)] pr-[max(1rem,env(safe-area-inset-right))] pl-[max(1rem,env(safe-area-inset-left))] md:hidden">
          <Link href="/chat" aria-label="moloko">
            <Logo size="sm" />
          </Link>
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon" asChild>
              <Link href="/search" aria-label={t("nav.search")}>
                <Search />
              </Link>
            </Button>
          </div>
        </header>

        {/* The agents chip, one for every width: on a phone in the top bar left of search, on a
            desktop in the top right corner, over the page's top padding. */}
        <div className="fixed top-[calc(env(safe-area-inset-top)+0.625rem)] right-[calc(max(1rem,env(safe-area-inset-right))+2.5rem)] z-20 md:top-3 md:right-6">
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

        {/* Phone bar, one-handed, a glass capsule floating over the page: the work list, «Новое»
            (the cow) in the middle, the agents. */}
        <nav
          aria-label={t("nav.label")}
          className="fixed bottom-[calc(env(safe-area-inset-bottom)+0.5rem)] left-[max(0.75rem,env(safe-area-inset-left))] right-[max(0.75rem,env(safe-area-inset-right))] z-10 mx-auto grid max-w-md grid-cols-3 rounded-full glass md:hidden keyboard-open:hidden"
        >
          <WorkTab open={work} onOpen={() => setWork(true)} />
          <Link
            href="/chat/new"
            data-testid="new-cow"
            aria-current={pathname === "/chat/new" ? "page" : undefined}
            className="relative flex min-h-14 flex-col items-center justify-end gap-0.5 px-1 py-1.5 text-[0.6875rem] leading-tight font-medium"
          >
            <span className="flex size-9 items-center justify-center rounded-full bg-[#10142b] ring-1 ring-white/15 active:scale-95">
              <PixelCow mood="happy" size={26} />
            </span>
            <span>{t("work.new")}</span>
          </Link>
          <TabLink item={AGENTS} active={isActive(pathname, AGENTS.match ?? AGENTS.href)} />
        </nav>
      </div>
    </div>
    <Dialog open={work} onClose={() => setWork(false)} variant="sheet" labelledBy="work-title" data-testid="work-sheet">
      <div className="flex max-h-[85dvh] flex-col">
        {/* Stays on top while the list under it scrolls; the sheet closes with its button, not only the strip above. */}
        <div className="flex shrink-0 items-center justify-between gap-2 px-4 pt-4 pb-2">
          <p id="work-title" className="font-pixel text-xl">
            {t("work.open")}
          </p>
          <div className="flex items-center gap-1">
            <ConnectionStatus />
            <Button variant="ghost" size="icon" asChild>
              <Link href="/chat/new" onClick={() => setWork(false)} aria-label={t("work.newLabel")} title={t("work.newLabel")} data-testid="work-sheet-new">
                <SquarePen />
              </Link>
            </Button>
            <Button variant="ghost" size="icon" asChild>
              <Link href="/search" onClick={() => setWork(false)} aria-label={t("work.searchLabel")} title={t("work.searchLabel")} data-testid="work-sheet-search">
                <Search />
              </Link>
            </Button>
            <Button variant="ghost" size="icon" onClick={() => setWork(false)} aria-label={t("common.close")} data-testid="work-sheet-close">
              <X />
            </Button>
          </div>
        </div>
        <div className="flex min-h-0 flex-col gap-3 overflow-y-auto px-4 pb-4">
          {/* The places as tiles, then «Проекты», then the owner's chats and tasks (#128). */}
          <nav aria-label={t("work.more")} className="flex flex-col gap-2" data-testid="work-sections">
            <div className="grid grid-cols-5 gap-1.5">
              {SECTIONS.map((item) => (
                <SheetTile key={item.href} item={item} active={isActive(pathname, item.match ?? item.href)} onNavigate={() => setWork(false)} />
              ))}
            </div>
          </nav>
          <Button
            variant="outline"
            className="justify-start gap-2 rounded-2xl"
            onClick={() => {
              setWork(false);
              setProjects(true);
            }}
            data-testid="work-sheet-projects"
          >
            <Folders /> {t("work.projects")}
          </Button>
          <WorkList onNavigate={() => setWork(false)} className="border-t border-(--glass-line) pt-3" />
        </div>
      </div>
    </Dialog>
    <ProjectsDialog open={projects} onClose={() => setProjects(false)} />
    <Notifier />
    <RegisterServiceWorker />
    <TimeZoneSync />
    </ConfirmProvider>
    </RealtimeProvider>
  );
}

function SidebarLink({ item, active, title }: { item: NavItem; active: boolean; title?: string }) {
  const t = useTranslations("nav");
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      title={title ?? `${t(item.labelKey)} — ${t(`hints.${item.labelKey}`)}`}
      className={cn(
        "flex h-9 items-center gap-2.5 rounded-xl px-3 text-sm font-medium transition-colors sidebar-collapsed:size-10 sidebar-collapsed:justify-center sidebar-collapsed:p-0",
        active ? "bg-accent text-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground",
      )}
    >
      <Icon className="size-4 shrink-0" />
      <span className="flex-1 truncate sidebar-collapsed:sr-only">{t(item.labelKey)}</span>
    </Link>
  );
}

/** In the place of the old RU/EN switch (owner, 2026-12-04): the gear opens the settings. */
function SettingsButton({ active }: { active: boolean }) {
  const t = useTranslations("nav");
  return (
    <Button variant="ghost" size="icon" asChild className={cn(active && "bg-accent text-foreground")}>
      <Link
        href="/settings"
        aria-label={t("settings")}
        title={t("settings")}
        aria-current={active ? "page" : undefined}
        data-testid="sidebar-settings"
      >
        <Settings />
      </Link>
    </Button>
  );
}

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
    <Link
      href={item.href}
      aria-label={t(item.labelKey)}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex min-h-14 flex-col items-center justify-end gap-1 px-1 py-1.5 text-[0.6875rem] leading-tight font-medium",
        active ? "text-sky" : "text-muted-foreground",
      )}
    >
      <Icon className="size-5" />
      <span className="line-clamp-1 text-center" aria-hidden="true">
        {t(item.labelKey)}
      </span>
    </Link>
  );
}

/** Opens the work list; a dot and the number say that something waits for the owner. */
function WorkTab({ open, onOpen }: { open: boolean; onOpen: () => void }) {
  const t = useTranslations();
  const waiting = useWaitingCount();
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-haspopup="dialog"
      aria-expanded={open}
      title={t("work.openHint")}
      data-testid="work-tab"
      className="relative flex min-h-14 flex-col items-center justify-end gap-1 px-1 py-1.5 text-[0.6875rem] leading-tight font-medium text-muted-foreground"
    >
      <Menu className="size-5" aria-hidden />
      <span>{t("work.open")}</span>
      {waiting > 0 && (
        <span className="absolute top-1 right-[calc(50%-1.6rem)] min-w-4 rounded-full bg-amber-400 px-1 text-center text-xs leading-4 font-semibold text-amber-950">
          {waiting}
          <span className="sr-only"> — {t("work.waiting")}</span>
        </span>
      )}
    </button>
  );
}

function SheetTile({ item, active, onNavigate }: { item: NavItem; active: boolean; onNavigate: () => void }) {
  const t = useTranslations("nav");
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      title={t(`hints.${item.labelKey}`)}
      className={cn(
        "flex min-h-14 min-w-0 flex-col items-center justify-center gap-1 rounded-2xl px-0.5 py-2 text-center transition-colors",
        active ? "bg-primary text-primary-foreground" : "bg-foreground/5 hover:bg-foreground/10",
      )}
    >
      <Icon className={cn("size-5 shrink-0", active ? "" : "text-muted-foreground")} aria-hidden />
      <span className="w-full truncate text-[0.6875rem] leading-tight font-medium">{t(item.labelKey)}</span>
    </Link>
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
