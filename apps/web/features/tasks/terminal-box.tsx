"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { cn } from "@/lib/utils";

/**
 * A command and a file change inside the chat, as Claude Code shows them: a small dark
 * terminal (`$ command`, its output folded to a few lines) and a diff with the removed lines
 * in red and the added ones in green. Only what the backend recorded is drawn.
 */

const FOLD = 4;

function Fold({ lines, max, render }: { lines: string[]; max: number; render: (shown: string[]) => React.ReactNode }) {
  const t = useTranslations("tasks.timeline");
  const [open, setOpen] = useState(false);
  const id = useId();
  const long = lines.length > max;
  const shown = long && !open ? lines.slice(0, max) : lines;
  return (
    <>
      <div id={id} className={cn(open && "max-h-[60vh] overflow-y-auto")}>
        {render(shown)}
      </div>
      {long && (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen((v) => !v)}
          className="relative hit-area block w-full border-t border-current/10 px-3 py-1 text-left text-[11px] opacity-70 hover:opacity-100"
        >
          {open ? t("less") : t("moreLines", { count: lines.length - max })}
        </button>
      )}
    </>
  );
}

/** `$ command` and what it printed (folded); a failed one in red. */
export function TerminalBox({ command, output, failed }: { command: string; output?: string | null; failed?: boolean }) {
  const lines = (output ?? "").trimEnd().split("\n");
  const hasOutput = Boolean(output?.trim());
  return (
    <div className="overflow-hidden rounded-lg bg-[var(--code-bg)] ring-1 ring-(--glass-line) font-mono text-xs leading-5 text-[var(--code-fg)]" data-testid="terminal-box">
      <div className="flex gap-2 px-3 py-1.5">
        <span aria-hidden className="text-[#8fd16f] select-none">
          $
        </span>
        <span className="min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{command}</span>
      </div>
      {hasOutput && (
        <Fold
          lines={lines}
          max={FOLD}
          render={(shown) => (
            <pre className={cn("border-t border-white/10 px-3 py-1.5 whitespace-pre-wrap [overflow-wrap:anywhere] opacity-80", failed && "text-[#ff8a80] opacity-100")}>
              {shown.join("\n")}
            </pre>
          )}
        />
      )}
    </div>
  );
}

/** Lines of «- old» / «+ new» as a diff. */
export function DiffBox({ diff }: { diff: string }) {
  const lines = diff.trimEnd().split("\n");
  return (
    <div className="overflow-hidden rounded-lg border bg-step-box font-mono text-xs leading-5" data-testid="diff-box">
      <Fold
        lines={lines}
        max={12}
        render={(shown) => (
          <div className="py-1">
            {shown.map((line, i) => {
              const sign = line.startsWith("+ ") || line === "+" ? "+" : line.startsWith("- ") || line === "-" ? "-" : "";
              return (
                <div
                  key={i}
                  className={cn(
                    "flex gap-2 px-3 whitespace-pre-wrap [overflow-wrap:anywhere]",
                    sign === "+" && "bg-grass/12 text-grass",
                    sign === "-" && "bg-destructive/10 text-destructive",
                  )}
                >
                  <span aria-hidden className="w-2 shrink-0 select-none">
                    {sign}
                  </span>
                  <span className="min-w-0">{sign ? line.slice(2) : line}</span>
                </div>
              );
            })}
          </div>
        )}
      />
    </div>
  );
}

/** A text that is a diff («- …» / «+ …» lines only), as Claude Code's file edits are recorded. */
export function isDiff(text: string | null | undefined): text is string {
  const lines = (text ?? "").trimEnd().split("\n");
  return lines.length > 0 && lines[0] !== "" && lines.every((l) => /^[+-]( |$)/.test(l));
}
