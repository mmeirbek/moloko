import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { ArtifactsView } from "@/features/artifacts/artifacts-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.artifacts");
  return { title: t("title") };
}

export default async function ArtifactsPage() {
  const t = await getTranslations("pages.artifacts");
  return (
    <Page width="wide">
      <PageHeader title={t("title")} description={t("description")} />
      <ArtifactsView />
    </Page>
  );
}
