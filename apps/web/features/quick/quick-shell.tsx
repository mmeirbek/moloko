"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { ConfirmProvider } from "@/components/ui/confirm";
import { WalkingCow } from "@/features/mascot/pixel-cow";
import { authKeys, getMe } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { RealtimeProvider } from "@/lib/realtime/provider";

import { inDesktopApp } from "./desktop";
import { DesktopNotifier } from "./desktop-notifier";
import { QuickPanel } from "./quick-panel";

/**
 * In the desktop window, every link that leaves /quick is a real navigation, which the app hands
 * to the system browser. Next's <Link> would otherwise swap the page inside the small window.
 */
function useLinksLeaveTheWindow() {
  useEffect(() => {
    if (!inDesktopApp()) return;
    const onClick = (e: MouseEvent) => {
      const link = (e.target as Element | null)?.closest?.("a[href]");
      if (!(link instanceof HTMLAnchorElement)) return;
      const url = new URL(link.href, window.location.href);
      if (url.origin === window.location.origin && (url.pathname === "/quick" || url.pathname.startsWith("/quick/"))) return;
      e.preventDefault();
      e.stopPropagation();
      window.location.assign(url.href);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);
}

/** /quick: the small window of the desktop app. */
export function QuickShell() {
  const t = useTranslations("common");
  const router = useRouter();
  const me = useQuery({ queryKey: authKeys.me, queryFn: ({ signal }) => getMe(signal) });
  const signedOut = me.error instanceof ApiError && me.error.isUnauthenticated;
  useLinksLeaveTheWindow();

  useEffect(() => {
    if (signedOut) router.replace("/login?next=/quick");
  }, [signedOut, router]);

  if (!me.data) {
    return (
      <div className="flex h-dvh flex-col items-center justify-center gap-3 bg-background text-sm text-muted-foreground">
        <WalkingCow size={64} />
        <span>{t("loading")}</span>
      </div>
    );
  }
  return (
    <RealtimeProvider>
      <ConfirmProvider>
        <DesktopNotifier />
        <QuickPanel />
      </ConfirmProvider>
    </RealtimeProvider>
  );
}
