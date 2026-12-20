"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Ellipsis, FolderInput, Star, StarOff, Trash2 } from "@/components/icons";
import { usePlacement, type ItemRef } from "@/features/projects/use-placement";
import { cn } from "@/lib/utils";

const MENU_WIDTH = 224;

/**
 * The «⋯» of a row, like ChatGPT's: star / unstar, move to a project, delete. A small menu at
 * the button (fixed, so the scrolling list never clips it; it opens upwards near the bottom).
 */
export function RowMenu({
  item,
  title,
  starred,
  current,
  onMove,
  onDelete,
}: {
  item: ItemRef;
  title: string;
  starred: boolean;
  current?: boolean;
  onMove: () => void;
  onDelete?: () => void;
}) {
  const t = useTranslations("work.menu");
  const place = usePlacement();
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ top?: number; bottom?: number; left: number } | null>(null);
  const openedAt = useRef<number | null>(null);

  useEffect(() => {
    if (!at) return;
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent && e.key !== "Escape") return;
      if (e.target instanceof Node && (menu.current?.contains(e.target) || button.current?.contains(e.target))) return;
      if (e instanceof KeyboardEvent) e.preventDefault(); // Escape closes the menu, not the sheet around it
      setAt(null);
    };
    // Only a scroll that moved the row: a scroll event that lands just after the tap (the list
    // brought the row into view) would close the menu the moment it opened.
    const onResize = () => setAt(null);
    const onScroll = () => {
      if (button.current?.getBoundingClientRect().top !== openedAt.current) setAt(null);
    };
    document.addEventListener("pointerdown", close, true);
    document.addEventListener("keydown", close, true);
    window.addEventListener("resize", onResize);
    document.addEventListener("scroll", onScroll, true);
    menu.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
    return () => {
      document.removeEventListener("pointerdown", close, true);
      document.removeEventListener("keydown", close, true);
      window.removeEventListener("resize", onResize);
      document.removeEventListener("scroll", onScroll, true);
    };
  }, [at]);

  function open() {
    if (at) return setAt(null);
    const r = button.current!.getBoundingClientRect();
    openedAt.current = r.top;
    const left = Math.max(8, Math.min(r.right - MENU_WIDTH, window.innerWidth - MENU_WIDTH - 8));
    const below = window.innerHeight - r.bottom > 180;
    setAt(below ? { top: r.bottom + 4, left } : { bottom: window.innerHeight - r.top + 4, left });
  }

  function run(action: () => void) {
    setAt(null);
    action();
  }

  const entry = "flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm hover:bg-accent focus:bg-accent focus:outline-none pointer-coarse:min-h-11";
  return (
    <>
      <button
        ref={button}
        type="button"
        aria-label={t("label", { title })}
        aria-haspopup="menu"
        aria-expanded={Boolean(at)}
        onClick={open}
        data-testid="row-menu"
        className={cn(
          "relative hit-area flex size-8 shrink-0 items-center justify-center rounded-md",
          current ? "text-foreground" : "text-muted-foreground hover:text-foreground",
          // With a mouse it floats over the row's end (the title keeps its width), like ChatGPT's.
          "[@media(hover:hover)]:absolute [@media(hover:hover)]:right-1",
          "[@media(hover:hover)]:bg-accent",
          // Hidden until hover only where there is hover: touch screens always see it.
          !at && "focus:opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover:opacity-100",
        )}
      >
        <Ellipsis className="size-4" />
      </button>
      {at && (
        <div
          ref={menu}
          role="menu"
          aria-label={title}
          style={{ ...at, width: MENU_WIDTH }}
          className="fixed z-50 flex flex-col rounded-2xl p-1.5 text-card-foreground glass-strong"
          data-testid="row-menu-list"
        >
          <button
            type="button"
            role="menuitem"
            className={entry}
            onClick={() => run(() => place.mutate({ item, change: { starred: !starred } }))}
            data-testid="row-menu-star"
          >
            {starred ? <StarOff className="size-4" /> : <Star className="size-4" />}
            {starred ? t("unstar") : t("star")}
          </button>
          <button type="button" role="menuitem" className={entry} onClick={() => run(onMove)} data-testid="row-menu-move">
            <FolderInput className="size-4" />
            {t("move")}
          </button>
          {onDelete && (
            <button
              type="button"
              role="menuitem"
              className={cn(entry, "text-destructive")}
              onClick={() => run(onDelete)}
              data-testid="row-menu-delete"
            >
              <Trash2 className="size-4" />
              {t("delete")}
            </button>
          )}
        </div>
      )}
    </>
  );
}
