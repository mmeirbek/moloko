"use client";

import { useEffect } from "react";

import { keyboardOpen, opensKeyboard } from "./keyboard";

/**
 * Marks <html data-keyboard> while the phone's keyboard is open (see keyboard.ts) and keeps the
 * visible height above it in `--vvh`. When it opens
 * over the chat's message box, the whole box — with its send button — is brought above it.
 */
export function useKeyboard() {
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return;
    const root = document.documentElement;
    let open = false;
    const update = () => {
      const active = document.activeElement as HTMLElement | null;
      const typing = opensKeyboard(active as (HTMLElement & { type?: string; readOnly?: boolean }) | null);
      const next = keyboardOpen(root.clientHeight, vv.height, vv.scale, typing);
      // The visible height above the keyboard: the chat shrinks to it, so its composer sits on the keyboard.
      if (next) root.style.setProperty("--vvh", `${Math.round(vv.height)}px`);
      if (next === open) return;
      open = next;
      if (open) {
        root.dataset.keyboard = "open";
        active?.closest("[data-composer]")?.scrollIntoView({ block: "end" });
      } else {
        delete root.dataset.keyboard;
        root.style.removeProperty("--vvh");
      }
    };
    vv.addEventListener("resize", update);
    document.addEventListener("focusin", update);
    document.addEventListener("focusout", update);
    return () => {
      vv.removeEventListener("resize", update);
      document.removeEventListener("focusin", update);
      document.removeEventListener("focusout", update);
      delete root.dataset.keyboard;
      root.style.removeProperty("--vvh");
    };
  }, []);
}
