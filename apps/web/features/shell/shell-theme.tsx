"use client";

import { useTheme } from "next-themes";
import { useEffect } from "react";

import { postToShell } from "@/lib/shell";

/** Tells the phone app whether moloko is dark, so the status bar icons stay readable. */
export function ShellTheme() {
  const { resolvedTheme } = useTheme();
  useEffect(() => {
    if (resolvedTheme) postToShell({ type: "theme", dark: resolvedTheme === "dark" });
  }, [resolvedTheme]);
  return null;
}
