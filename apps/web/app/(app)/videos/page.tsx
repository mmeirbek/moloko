import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { VideosView } from "@/features/videos/videos-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.videos");
  return { title: t("title") };
}

export default async function VideosPage() {
  const t = await getTranslations("pages.videos");
  return (
    <Page width="wide">
      <PageHeader title={t("title")} description={t("description")} />
      <VideosView />
    </Page>
  );
}
