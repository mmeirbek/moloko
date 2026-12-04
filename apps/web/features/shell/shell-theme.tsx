"use client";

import { useTheme } from "next-themes";
import { useEffect } from "react";

import { postToShell } from "@/lib/shell";

/**
 * Keeps the status bar the colour of the page: tells the phone app whether moloko is dark (its
 * status bar icons), and points `<meta name="theme-color">` (Safari, the installed PWA) at the
 * page's own background — the in-app theme and style, not only the system's light or dark.
 */
export function ShellTheme() {
  const { resolvedTheme } = useTheme();
  useEffect(() => {
    if (resolvedTheme) postToShell({ type: "theme", dark: resolvedTheme === "dark" });
  }, [resolvedTheme]);
  useEffect(() => {
    const sync = () => {
      const color = getComputedStyle(document.body).backgroundColor;
      if (!color) return;
      for (const meta of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) meta.content = color;
    };
    sync();
    // The style (a class or variables on <html>) can change without a theme change.
    const observer = new MutationObserver(sync);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "style", "data-style"] });
    return () => observer.disconnect();
  }, [resolvedTheme]);
  return null;
}
