"use client";

import { useEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { dragOffset, isPhone, shouldClose } from "./model/sheet";

/** Whether the screen is phone-sized (the panel becomes a bottom sheet). */
export function usePhone(): boolean {
  const [phone, setPhone] = useState(false);
  useEffect(() => {
    const update = () => setPhone(isPhone(window.innerWidth));
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);
  return phone;
}

/**
 * The agent panel's frame: a bottom sheet on phones (drag the handle down, tap outside or press
 * Esc to close), a panel over the right side of the map on wider screens.
 */
export function AgentSheet({ phone, onClose, children }: { phone: boolean; onClose: () => void; children: ReactNode }) {
  const sheet = useRef<HTMLDivElement>(null);
  const drag = useRef<{ y: number; t: number; dy: number; speed: number } | null>(null);
  const [offset, setOffset] = useState(0);
  // slides up when it opens
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(true));
    return () => cancelAnimationFrame(id);
  }, []);

  useEffect(() => {
    if (!phone) return;
    const html = document.documentElement;
    const before = html.style.overflow;
    html.style.overflow = "hidden"; // the page does not scroll under the sheet
    return () => {
      html.style.overflow = before;
    };
  }, [phone]);

  if (!phone) {
    return (
      <div className="absolute inset-y-2 right-2 z-10 flex w-80 max-w-[calc(100%-1rem)] flex-col">{children}</div>
    );
  }

  const down = (e: PointerEvent<HTMLDivElement>) => {
    drag.current = { y: e.clientY, t: e.timeStamp, dy: 0, speed: 0 };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d) return;
    const dy = e.clientY - d.y;
    d.speed = (dy - d.dy) / Math.max(1, e.timeStamp - d.t);
    d.dy = dy;
    d.t = e.timeStamp;
    setOffset(dragOffset(dy));
  };
  const up = () => {
    const d = drag.current;
    drag.current = null;
    if (d && shouldClose(d.dy, d.speed, sheet.current?.offsetHeight ?? 400)) onClose();
    else setOffset(0);
  };

  return (
    <div className="fixed inset-0 z-50 flex flex-col justify-end">
      {/* the dimmed page: a tap closes the sheet (the sheet's own close button is for keyboards) */}
      <div
        aria-hidden
        className={cn("absolute inset-0 bg-black/35 transition-opacity duration-200", shown ? "opacity-100" : "opacity-0")}
        onClick={onClose}
      />
      <div
        ref={sheet}
        data-testid="agent-sheet"
        className={cn(
          "relative flex max-h-[78dvh] flex-col rounded-t-2xl border-t bg-card pb-[env(safe-area-inset-bottom)] shadow-2xl",
          offset === 0 && "transition-transform duration-200 motion-reduce:transition-none",
        )}
        style={{ transform: shown ? `translateY(${offset}px)` : "translateY(100%)" }}
      >
        <div
          className="flex h-6 shrink-0 cursor-grab touch-none items-center justify-center"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={up}
        >
          <span className="h-1.5 w-10 rounded-full bg-muted-foreground/40" />
        </div>
        <div className="flex min-h-0 flex-1 flex-col">{children}</div>
      </div>
    </div>
  );
}
