"use client";

import type { TaskOut } from "@moloko/shared-types";
import { useTranslations } from "next-intl";

import { Check } from "@/components/icons";
import { cn } from "@/lib/utils";

type Item = NonNullable<TaskOut["checklist"]>[number];

export function checklistDone(items: Item[]): number {
  return items.filter((i) => i.status === "done").length;
}

/** The short plan the agent keeps while it works (like Claude Code's todo list), as the
 *  backend stored it: it never says more than the agent wrote. */
export function TaskChecklist({ items }: { items: Item[] | undefined }) {
  const t = useTranslations("tasks.chat");
  if (!items?.length) return null;
  const word = { done: t("checklistDone"), in_progress: t("checklistNow"), pending: t("checklistTodo") };
  return (
    <section className="flex flex-col gap-1 text-sm" data-testid="task-checklist">
      <h3 className="text-xs text-muted-foreground">{t("checklist", { done: checklistDone(items), total: items.length })}</h3>
      <ul className="flex flex-col gap-0.5">
        {items.map((item, i) => (
          <li key={i} className="flex items-start gap-2" data-status={item.status}>
            {item.status === "done" ? (
              <Check className="mt-0.5 size-3.5 shrink-0 text-grass" aria-hidden />
            ) : (
              <span
                className={cn("mt-1 size-2.5 shrink-0 border", item.status === "in_progress" && "border-sky bg-sky")}
                aria-hidden
              />
            )}
            <span
              className={cn(
                "min-w-0 break-words",
                item.status === "done" && "text-muted-foreground line-through",
                item.status === "in_progress" && "font-medium",
              )}
            >
              {item.text}
              <span className="sr-only"> ({word[item.status]})</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
