"use client";

import { useTranslations } from "next-intl";
import { createContext, useCallback, useContext, useId, useSyncExternalStore, type ReactNode } from "react";

import { PanelRight, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

/**
 * The chat fills the screen; the chats and tasks are in the work list (phones: «Работа»).
 * Phones: the header, the page's padding and the room for the bottom bar — which pads itself
 * with the iPhone's home-indicator inset — leave exactly this much; without subtracting the
 * inset the page grew 34 px past the screen and scrolled itself instead of the chat.
 * With the keyboard open (no bottom bar, `--vvh` = the height above the keyboard) the chat fits
 * exactly above the keyboard, so the composer sits on it like in ChatGPT.
 * A chat and a task use the same screen.
 */
export function ChatScreen({ children }: { children: ReactNode }) {
  return (
    <section className="-mt-2 flex h-[calc(100dvh-10.5rem-env(safe-area-inset-top)-env(safe-area-inset-bottom))] min-w-0 flex-col max-md:keyboard-open:h-[calc(var(--vvh,100dvh)-5.5rem-env(safe-area-inset-top))] md:h-[calc(100dvh-5.5rem)]">
      {children}
    </section>
  );
}

const DESKTOP = "(min-width: 1024px)";
const listeners = new Set<() => void>();
const subscribe = (cb: () => void) => {
  listeners.add(cb);
  const query = window.matchMedia?.(DESKTOP);
  query?.addEventListener("change", cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    query?.removeEventListener("change", cb);
    window.removeEventListener("storage", cb);
  };
};

/** The right panel's state. Desktop: a column, open or closed as last left (per kind: a task's
 *  is open at first, a chat's closed). Phones: a sheet, closed until asked for. */
function usePanel(kind: "task" | "chat") {
  const key = `moloko.panel.${kind}`;
  const read = useCallback(() => {
    const desktop = window.matchMedia?.(DESKTOP).matches ?? true;
    const saved = window.localStorage.getItem(key);
    const column = saved === null ? kind === "task" : saved === "1";
    const sheet = window.sessionStorage.getItem(`${key}.sheet`) === "1";
    return `${desktop ? "d" : "p"}${column ? 1 : 0}${sheet ? 1 : 0}`;
  }, [key, kind]);
  const state = useSyncExternalStore(subscribe, read, () => "d00");
  const desktop = state[0] === "d";
  const column = state[1] === "1";
  const sheet = state[2] === "1";
  const set = (fn: () => void) => {
    fn();
    for (const cb of listeners) cb();
  };
  return {
    desktop,
    open: desktop ? column : sheet,
    column: desktop && column,
    sheet: !desktop && sheet,
    toggle: () =>
      set(() => {
        if (desktop) window.localStorage.setItem(key, column ? "0" : "1");
        else window.sessionStorage.setItem(`${key}.sheet`, sheet ? "0" : "1");
      }),
    closeSheet: () => set(() => window.sessionStorage.setItem(`${key}.sheet`, "0")),
  };
}

const ClosePanelSheet = createContext<() => void>(() => {});

/** Show something of the conversation from the panel: on phones the sheet closes first, then
 *  the element (an approval's card, by its `data-approval-id`) is scrolled to and focused. */
export function useShowInConversation() {
  const close = useContext(ClosePanelSheet);
  return (selector: string) => {
    close();
    window.setTimeout(() => {
      const el = [...document.querySelectorAll<HTMLElement>(selector)].find((x) => !x.closest("[data-testid=chat-panel]"));
      el?.scrollIntoView({ block: "center", behavior: "smooth" });
      el?.focus({ preventScroll: true });
    }, 50);
  };
}

/**
 * A chat's screen (a task's too, #130): a slim header — the name, a task's progress, room for
 * the chat's star and project (#128) and the panel's button — then the conversation, and on the
 * right its panel: for a task its state, approvals, changes, plan and agents (never its steps:
 * they are in the conversation); for a chat its role, model and memory. Desktop: a column the
 * button folds away. Phones: the same button opens it as a sheet from the bottom.
 */
export function ChatFrame({
  kind,
  title,
  meta,
  actions,
  panel,
  children,
  badge,
}: {
  kind: "task" | "chat";
  /** The chat's or the task's name: the page's heading. */
  title: string;
  /** Next to the name: a task's progress. */
  meta?: ReactNode;
  /** Before the panel's button: the chat's star and project (#128). */
  actions?: ReactNode;
  panel: ReactNode;
  children: ReactNode;
  /** A dot on the button: something in the panel waits for the owner (an approval). */
  badge?: boolean;
}) {
  const t = useTranslations("chat.panel");
  // One name for the chat's and the task's panel (owner, 2026-12-05).
  const panelTitle = t("title");
  const state = usePanel(kind);
  const titleId = useId();
  const panelId = useId();
  return (
    // Desktop: the header and the panel use the page's empty top band (md:-mt-12).
    <ClosePanelSheet.Provider value={state.closeSheet}>
    <div className="flex h-full min-h-0 min-w-0 gap-6">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="mx-auto flex h-11 w-full max-w-3xl shrink-0 items-center gap-2 md:-mt-12" data-testid="chat-header">
          <h1 className="min-w-0 truncate text-sm font-medium" data-testid="chat-title">
            {title}
          </h1>
          {meta}
          <span className="ml-auto flex shrink-0 items-center gap-1">
            {actions}
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-expanded={state.open}
              aria-controls={state.column ? panelId : undefined}
              aria-label={state.open ? t("hide") : t("show")}
              title={state.open ? t("hide") : t("show")}
              onClick={state.toggle}
              className={cn("relative text-muted-foreground", state.open && "text-foreground")}
              data-testid="chat-panel-toggle"
            >
              <PanelRight />
              {badge && <span aria-hidden className="absolute top-1.5 right-1.5 size-2 rounded-full bg-amber-500 ring-2 ring-background" />}
            </Button>
          </span>
        </header>
        {children}
      </div>
      {state.column && (
        <aside id={panelId} aria-labelledby={titleId} className="flex w-80 shrink-0 flex-col overflow-y-auto pb-2 md:-mt-12" data-testid="chat-panel">
          <h2 id={titleId} className="sr-only">
            {panelTitle}
          </h2>
          {panel}
        </aside>
      )}
      <Dialog open={state.sheet} onClose={state.closeSheet} variant="sheet" labelledBy={titleId} data-testid="chat-panel-sheet">
        <div className="flex max-h-[85dvh] flex-col">
          <div className="flex items-center justify-between gap-2 px-4 pt-2 pb-1">
            <span aria-hidden className="absolute left-1/2 top-2 h-1 w-10 -translate-x-1/2 rounded-full bg-border" />
            <h2 id={titleId} className="pt-3 text-base font-semibold">
              {panelTitle}
            </h2>
            <Button type="button" variant="ghost" size="icon" onClick={state.closeSheet} aria-label={t("close")} data-testid="chat-panel-close">
              <X />
            </Button>
          </div>
          <div className="overflow-y-auto px-3 pb-4" data-testid="chat-panel">
            {panel}
          </div>
        </div>
      </Dialog>
    </div>
    </ClosePanelSheet.Provider>
  );
}
