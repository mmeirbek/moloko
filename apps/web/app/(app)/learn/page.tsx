import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { LearnView } from "@/features/learning/learn-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.learn");
  return { title: t("title") };
}

export default async function LearnPage() {
  const t = await getTranslations("pages.learn");
  return (
    <Page>
      <PageHeader title={t("title")} description={t("description")} />
      <LearnView />
    </Page>
  );
}
