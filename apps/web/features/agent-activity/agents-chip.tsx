"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

import { markSeen, useSeenAt } from "./seen";
import { DOT, useActivity, WorkTree } from "./work-tree";

/**
 * The agents chip in the top bar, like Claude Code's: a dot (amber = something waits for the
 * owner, red = a failure not seen yet, green = agents at work, grey = all quiet) and a few
 * words. It opens the agents panel: on a phone a sheet from the bottom, on a desktop a window
 * under the chip. Renders only the realtime store (snapshot + live events).
 */
export function AgentsChip({ className }: { className?: string }) {
  const t = useTranslations("agentActivity");
  const seenAt = useSeenAt();
  const [open, setOpen] = useState(false);
  // While the panel is open the failures it lists stay as they were when it opened.
  const [shownSince, setShownSince] = useState(seenAt);
  const { summary } = useActivity(seenAt);
  const words = {
    running: t("chip.running", { count: summary.running }),
    waiting: t("chip.waiting", { count: summary.waiting }),
    failed: t("chip.failed", { count: summary.failed }),
  };
  const label = summary.tone === "idle" ? t("chip.idle") : words[summary.tone];
  // Everything the chip knows in one line, for the tooltip, screen readers and the panel's title.
  const parts = (["running", "waiting", "failed"] as const).filter((k) => summary[k] > 0).map((k) => words[k]);
  const title = parts.length > 0 ? parts.join(" · ") : t("chip.idle");

  const show = () => {
    setShownSince(seenAt);
    setOpen(true);
    markSeen();
  };

  return (
    <>
      <button
        type="button"
        onClick={show}
        aria-haspopup="dialog"
        aria-expanded={open}
        title={title}
        aria-label={title}
        data-testid="agents-chip"
        data-tone={summary.tone}
        className={cn(
          "flex h-9 max-w-48 items-center gap-2 rounded-full px-3.5 text-sm font-medium transition-colors glass hover:bg-(--glass-strong)",
          className,
        )}
      >
        <span className={cn("size-2.5 shrink-0 rounded-full", DOT[summary.tone])} aria-hidden />
        <span className="truncate">{label}</span>
      </button>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        labelledBy="agents-panel-title"
        className="sm:mt-16 sm:mr-6 sm:ml-auto sm:w-[min(30rem,calc(100vw-2rem))]"
        data-testid="agents-panel"
      >
        {/* The title stays put and only the list scrolls: nothing slides under a see-through header. */}
        <div className="flex max-h-[80dvh] flex-col sm:max-h-[calc(100dvh-6rem)]">
          <div className="flex shrink-0 items-center gap-2 px-5 pt-4 pb-2">
            <span className={cn("size-2.5 shrink-0 rounded-full", DOT[summary.tone])} aria-hidden />
            <h2 id="agents-panel-title" className="flex-1 text-base font-semibold">
              {title}
            </h2>
            <Button variant="ghost" size="icon" onClick={() => setOpen(false)} aria-label={t("close")} data-testid="agents-panel-close">
              <X />
            </Button>
          </div>
          <div className="flex min-h-0 flex-col gap-3 overflow-y-auto px-3 pb-4">
            <WorkTree seenAt={shownSince} onNavigate={() => setOpen(false)} />
            <div className="flex gap-4 border-t border-(--glass-line) px-2 pt-3 text-sm font-medium text-sky">
              <Link href="/agents" onClick={() => setOpen(false)} className="underline-offset-2 hover:underline">
                {t("allAgents")}
              </Link>
              <Link href="/tasks" onClick={() => setOpen(false)} className="underline-offset-2 hover:underline">
                {t("allTasks")}
              </Link>
            </div>
          </div>
        </div>
      </Dialog>
    </>
  );
}
