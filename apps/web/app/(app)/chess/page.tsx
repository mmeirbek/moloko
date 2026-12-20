import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { ChessView } from "@/features/chess/chess-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.chess");
  return { title: t("title") };
}

export default async function ChessPage({ searchParams }: { searchParams: Promise<{ tab?: string | string[] }> }) {
  const t = await getTranslations("pages.chess");
  const { tab } = await searchParams;
  return (
    <Page width="wide">
      <PageHeader title={t("title")} description={t("description")} descriptionDesktopOnly />
      <ChessView initialTab={typeof tab === "string" ? tab : undefined} />
    </Page>
  );
}
