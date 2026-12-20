import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { MemoryMoreCards, SharedMemoryCard } from "@/features/memory/memory-cards";
import { CardBoundary } from "@/features/settings/card-boundary";
import { Collapsed } from "@/features/settings/collapsed";
import { HelpSection } from "@/features/settings/help-section";
import { ProfileSection } from "@/features/settings/profile-section";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.memory");
  return { title: t("title") };
}

/**
 * What moloko knows about the owner, its own place in the left bar (owner, 2026-12-20): the
 * profile every chat sees and the facts (with the learning switch) up front; rules, events and
 * the tidy-up journal behind «Дополнительно».
 */
export default async function MemoryPage() {
  const t = await getTranslations("pages.memory");
  const ts = await getTranslations("pages.settings");
  return (
    <Page className="max-w-3xl">
      <PageHeader title={t("title")} description={t("description")} />
      <div className="flex flex-col gap-4" data-testid="memory-page">
        <CardBoundary><ProfileSection /></CardBoundary>
        <CardBoundary><SharedMemoryCard /></CardBoundary>
        <Collapsed title={ts("more")} hint={ts("moreHint")} testId="memory-more">
          <CardBoundary><HelpSection /></CardBoundary>
          <CardBoundary><MemoryMoreCards /></CardBoundary>
        </Collapsed>
      </div>
    </Page>
  );
}
