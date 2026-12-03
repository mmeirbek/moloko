"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import { noticeText } from "@/features/notifications/notifier";
import { chatKeys } from "@/lib/api/chat";
import { loadPrefs } from "@/lib/notifications/rules";
import { useRealtimeClient } from "@/lib/realtime/provider";
import { useRealtimeStore } from "@/lib/realtime/store";

import { desktopNotice, inDesktopApp, notifyDesktop } from "./desktop";

/**
 * Desktop notifications for the desktop window: moloko writing first and approvals, while the
 * window is hidden or in the background. Quiet hours are the server's: it does not write first
 * then. Also keeps the shown chat current when moloko writes first.
 */
export function DesktopNotifier() {
  const t = useTranslations("notifications");
  const client = useRealtimeClient();
  const queryClient = useQueryClient();
  const seen = useRef(new Set<string>());

  useEffect(() => {
    if (!client) return;
    return client.subscribe((event) => {
      if (event.type === "moloko.reached_out") void queryClient.invalidateQueries({ queryKey: chatKeys.list });
      if (!inDesktopApp()) return;
      const notice = desktopNotice(event, loadPrefs(), seen.current);
      if (!notice || document.hasFocus()) return;
      const name = notice.agentName || (notice.agentId ? useRealtimeStore.getState().agents[notice.agentId]?.name : undefined);
      const { heading, text } = noticeText(notice, name, t);
      notifyDesktop(heading, text);
    });
  }, [client, queryClient, t]);

  return null;
}
