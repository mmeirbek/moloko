"use client";

import { useEffect, useRef, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * A modal on the native <dialog> (showModal): the browser traps focus, closes on Escape and
 * makes the page behind it inert. A click on the backdrop closes it too. `sheet` slides up
 * from the bottom edge (phone menus); `center` is a regular dialog. `bare` drops the glass pane
 * (a zoomed picture fills the box itself; a blurred layer under it would be a second full-screen blur).
 */
export function Dialog({
  open,
  onClose,
  labelledBy,
  variant = "center",
  bare = false,
  className,
  children,
  ...rest
}: {
  open: boolean;
  onClose: () => void;
  labelledBy?: string;
  variant?: "center" | "sheet";
  bare?: boolean;
  className?: string;
  children: ReactNode;
  "data-testid"?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      // The backdrop belongs to the <dialog> element itself; the content fills its box.
      onClick={(e) => e.target === e.currentTarget && onClose()}
      aria-labelledby={labelledBy}
      className={cn(
        // A glass window over the dimmed page (dimmed only: a second full-screen blur costs a phone
        // too much); on phones a sheet from the bottom.
        !bare && "glass-strong",
        "p-0 text-card-foreground backdrop:bg-black/30 dark:backdrop:bg-black/55",
        // Phones: every dialog is a sheet from the bottom, within the thumb's reach and never
        // taller than the screen (a long one scrolls inside).
        variant === "sheet"
          ? "mx-0 mt-auto mb-0 w-full max-w-none overflow-visible rounded-t-3xl pb-[env(safe-area-inset-bottom)]"
          : "max-h-[calc(100dvh-2rem)] overflow-y-auto max-sm:mx-0 max-sm:mt-auto max-sm:mb-0 max-sm:max-h-[90dvh] max-sm:w-full max-sm:max-w-none max-sm:rounded-t-3xl max-sm:pb-[env(safe-area-inset-bottom)] sm:m-auto sm:w-[min(32rem,calc(100vw-2rem))] sm:rounded-3xl",
        className,
      )}
      {...rest}
    >
      {open && children}
    </dialog>
  );
}
