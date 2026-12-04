"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { Folders, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Search, Settings, SquarePen, WifiOff, X, type IconComponent } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { ConfirmProvider } from "@/components/ui/confirm";
import { Dialog } from "@/components/ui/dialog";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { PixelCow } from "@/features/mascot/pixel-cow";
import { Notifier } from "@/features/notifications/notifier";
import { MilkGlass } from "@/features/mascot/milk-glass";
import { RegisterServiceWorker } from "@/features/notifications/register-sw";
import { ThemeToggle } from "@/features/preferences/theme-toggle";
import { ProjectsDialog } from "@/features/projects/projects-dialog";
import { useWaitingCount, WorkList } from "@/features/work/work-list";
import { authKeys, getMe, logout } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { ConnectionDot, RealtimeProvider } from "@/lib/realtime/provider";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

import { OFFICE, SECTIONS, type NavItem } from "./nav-items";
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
      {/* Desktop / tablet sidebar: the owner drags its edge to resize it, or folds it into an icon rail. */}
      <aside
        id="app-sidebar"
        aria-label={t("nav.sidebar")}
        className="sticky top-0 hidden h-dvh w-(--sidebar-width) shrink-0 flex-col border-r bg-card md:flex sidebar-collapsed:w-16"
      >
        <div className="flex h-16 shrink-0 items-center justify-between gap-2 px-3 sidebar-collapsed:justify-center sidebar-collapsed:px-0">
          <Link href="/chat" aria-label="moloko" className="min-w-0 sidebar-collapsed:hidden">
            <Logo />
          </Link>
          <SidebarToggle />
        </div>
        {/* Like ChatGPT's sidebar: «Новое», «Поиск», «Проекты», the sections — then the chats fill the rest. */}
        <div className="flex shrink-0 flex-col gap-0.5 px-2 pb-2 sidebar-collapsed:items-center">
          <Button asChild className="mb-1 w-full justify-start gap-2 sidebar-collapsed:size-10 sidebar-collapsed:justify-center sidebar-collapsed:p-0">
            <Link href="/chat/new" data-testid="new-chat-sidebar" title={`${t("work.new")} · ⌘⇧O / Ctrl+Shift+O`}>
              <SquarePen />
              <span className="sidebar-collapsed:sr-only">{t("work.new")}</span>
            </Link>
          </Button>
          <SidebarEntry
            icon={Search}
            label={t("work.search")}
            title={`${t("work.search")} · ⌘K / Ctrl+K`}
            href="/search"
            active={isActive(pathname, "/search")}
          />
          <SidebarEntry icon={Folders} label={t("work.projects")} title={t("work.projectsHint")} onClick={() => setProjects(true)} testId="projects-open" />
          <nav aria-label={t("nav.label")} className="contents" data-testid="sidebar-sections">
            {SECTIONS.map((item) => (
              <SidebarEntry
                key={item.href}
                icon={item.icon}
                label={t(`nav.${item.labelKey}`)}
                title={`${t(`nav.${item.labelKey}`)} — ${t(`nav.hints.${item.labelKey}`)}`}
                href={item.href}
                active={isActive(pathname, item.match ?? item.href)}
              />
            ))}
          </nav>
        </div>
        {/* The owner's chats and tasks: one scrollable list (favourites, what waits, by date). */}
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto border-t px-2 py-3 sidebar-collapsed:hidden">
          <WorkList />
        </div>
        <div className="hidden flex-1 sidebar-collapsed:block" />
        <div className="flex shrink-0 flex-col gap-2 border-t p-3 sidebar-collapsed:items-center sidebar-collapsed:px-2">
          <div className="flex items-center justify-between gap-2 sidebar-collapsed:hidden">
            <p className="truncate text-xs text-muted-foreground" title={user.username}>
              {t("auth.signedInAs", { name: displayName })}
            </p>
            <ConnectionStatus />
          </div>
          <div className="flex items-center justify-between gap-2 sidebar-collapsed:flex-col">
            <Button variant="ghost" size="icon" asChild>
              <Link href="/settings" aria-label={t("work.settingsLabel")} title={t("work.settingsLabel")} data-testid="sidebar-settings">
                <Settings />
              </Link>
            </Button>
            <span className="hidden sidebar-collapsed:inline-flex" title={t(`realtime.${status}`)}>
              <ConnectionDot />
              <span className="sr-only">{t(`realtime.${status}`)}</span>
            </span>
            <div className="flex items-center sidebar-collapsed:flex-col">
              <ThemeToggle />
              {signOutButton}
            </div>
          </div>
        </div>
        <SidebarResizer controls="app-sidebar" />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Phone top bar: brand, what needs you, search. Everything else lives under "More". */}
        <header className="sticky top-0 z-10 flex h-[calc(3.5rem+env(safe-area-inset-top))] items-center justify-between gap-2 border-b bg-card pt-[env(safe-area-inset-top)] pr-[max(1rem,env(safe-area-inset-right))] pl-[max(1rem,env(safe-area-inset-left))] md:hidden">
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

        <ConnectionBanner />

        <main
          id="main"
          tabIndex={-1}
          className="flex-1 pt-6 pb-[calc(6rem+env(safe-area-inset-bottom))] outline-none max-md:pr-[max(1rem,env(safe-area-inset-right))] max-md:pl-[max(1rem,env(safe-area-inset-left))] max-md:keyboard-open:pb-4 md:px-8 md:pt-16 md:pb-8"
        >
          {children}
        </main>

        {/* Phone bar, one-handed: the work list, «Новое» (the cow) in the middle, the office. */}
        <nav
          aria-label={t("nav.label")}
          className="fixed inset-x-0 bottom-0 z-10 grid grid-cols-3 border-t bg-card pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] md:hidden keyboard-open:hidden"
        >
          <WorkTab open={work} onOpen={() => setWork(true)} />
          <Link
            href="/chat/new"
            data-testid="new-cow"
            aria-current={pathname === "/chat/new" ? "page" : undefined}
            className="relative flex min-h-14 flex-col items-center justify-end gap-0.5 px-1 pb-2 text-xs leading-tight font-medium"
          >
            <span className="-mt-5 flex size-12 items-center justify-center rounded-2xl bg-[#10142b] shadow-lg ring-1 ring-black/20 active:scale-95">
              <PixelCow mood="happy" size={36} />
            </span>
            <span>{t("work.new")}</span>
          </Link>
          <TabLink item={OFFICE} active={isActive(pathname, OFFICE.match ?? OFFICE.href)} />
        </nav>
      </div>
    </div>
    <Dialog open={work} onClose={() => setWork(false)} variant="sheet" labelledBy="work-title" data-testid="work-sheet">
      <div className="flex max-h-[85dvh] flex-col gap-3 overflow-y-auto px-4 pb-4">
        {/* Stays on top while the list scrolls; the sheet closes with its button, not only the strip above. */}
        <div className="sticky top-0 z-10 -mx-4 flex items-center justify-between gap-2 bg-card px-4 pt-4 pb-2">
          <p id="work-title" className="font-pixel text-lg">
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
        {/* The places as tiles, then «Проекты», then the owner's chats and tasks (#128). */}
        <nav aria-label={t("work.more")} className="flex flex-col gap-2" data-testid="work-sections">
          <div className="grid grid-cols-5 gap-1.5">
            {SECTIONS.map((item) => (
              <SheetTile key={item.href} item={item} active={isActive(pathname, item.match ?? item.href)} onNavigate={() => setWork(false)} />
            ))}
          </div>
          <p className="px-1 text-xs text-muted-foreground" data-testid="work-moved">
            {t("work.moved.settings")}
          </p>
        </nav>
        <Button
          variant="outline"
          className="justify-start gap-2"
          onClick={() => {
            setWork(false);
            setProjects(true);
          }}
          data-testid="work-sheet-projects"
        >
          <Folders /> {t("work.projects")}
        </Button>
        <WorkList onNavigate={() => setWork(false)} className="border-t pt-3" />
      </div>
    </Dialog>
    <ProjectsDialog open={projects} onClose={() => setProjects(false)} />
    <Notifier />
    <RegisterServiceWorker />
    </ConfirmProvider>
    </RealtimeProvider>
  );
}

/** A row of the sidebar's top block: a link (a section, search) or a button («Проекты»). */
function SidebarEntry({
  icon: Icon,
  label,
  title,
  href,
  active,
  onClick,
  testId,
}: {
  icon: IconComponent;
  label: string;
  title: string;
  href?: string;
  active?: boolean;
  onClick?: () => void;
  testId?: string;
}) {
  const className = cn(
    "relative flex w-full items-center gap-3 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors sidebar-collapsed:size-10 sidebar-collapsed:justify-center sidebar-collapsed:p-0",
    active ? "bg-primary text-primary-foreground" : "text-foreground/80 hover:bg-accent hover:text-foreground",
  );
  const body = (
    <>
      <Icon className="size-4 shrink-0" />
      <span className="flex-1 truncate text-left sidebar-collapsed:sr-only">{label}</span>
    </>
  );
  return href ? (
    <Link href={href} aria-current={active ? "page" : undefined} title={title} className={className} data-testid={testId}>
      {body}
    </Link>
  ) : (
    <button type="button" onClick={onClick} title={title} aria-haspopup="dialog" className={className} data-testid={testId}>
      {body}
    </button>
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
        "flex min-h-14 flex-col items-center justify-center gap-1 px-1 py-2 text-xs leading-tight",
        active ? "font-medium text-foreground" : "text-muted-foreground",
      )}
    >
      <Icon className="size-5" />
      <span className="line-clamp-1 text-center" aria-hidden="true">
        {t(item.shortLabelKey ?? item.labelKey)}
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
      className="relative flex min-h-14 flex-col items-center justify-center gap-1 px-1 py-2 text-xs leading-tight text-muted-foreground"
    >
      <Menu className="size-5" aria-hidden />
      <span>{t("work.open")}</span>
      {waiting > 0 && (
        <span className="absolute top-1 right-[calc(50%-1.6rem)] bg-amber-400 px-1 text-xs leading-4 font-semibold text-amber-950 ring-2 ring-card">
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
        "flex min-h-14 min-w-0 flex-col items-center justify-center gap-1 rounded-xl border px-0.5 py-2 text-center transition-colors",
        active ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-accent",
      )}
    >
      <Icon className={cn("size-5 shrink-0", active ? "" : "text-muted-foreground")} aria-hidden />
      <span className="w-full truncate text-[0.6875rem] leading-tight font-medium">{t(item.tileLabelKey ?? item.labelKey)}</span>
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
