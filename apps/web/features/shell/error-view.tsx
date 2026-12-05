"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/features/mascot/empty-state";

/** A page that failed or does not exist: what happened, and the way back to the chat. */
export function ErrorView({ kind, retry }: { kind: "error" | "notFound"; retry?: () => void }) {
  const t = useTranslations("errorPage");
  return (
    <EmptyState
      title={t(`${kind}.title`)}
      hint={t(`${kind}.hint`)}
      mood="sad"
      className="py-16"
      action={
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          {retry && (
            <Button variant="outline" onClick={retry}>
              {t("retry")}
            </Button>
          )}
          <Button asChild>
            <Link href="/chat">{t("toChat")}</Link>
          </Button>
        </div>
      }
    />
  );
}
