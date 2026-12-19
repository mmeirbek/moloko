"use client";

import { useTheme } from "next-themes";
import { useEffect } from "react";

/**
 * Keeps the status bar the colour of the page: points `<meta name="theme-color">` (Safari, the
 * installed PWA) at the page's own background — the in-app theme, not only the system's.
 */
export function ShellTheme() {
  const { resolvedTheme } = useTheme();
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
