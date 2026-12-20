"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { hrefForHash } from "./sections";

/** `/settings#agents` (links and bookmarks from before the sections had pages) opens that page. */
export function SettingsHashRedirect() {
  const router = useRouter();
  useEffect(() => {
    const href = hrefForHash(window.location.hash);
    if (href) router.replace(href);
  }, [router]);
  return null;
}
