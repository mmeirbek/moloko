import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { PageHeader } from "@/components/layout/page-header";
import { AgentsPanel } from "@/features/agents/agents-panel";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.agents");
  return { title: t("title") };
}

export default async function AgentsPage() {
  const t = await getTranslations("pages.agents");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <AgentsPanel />
    </>
  );
}
