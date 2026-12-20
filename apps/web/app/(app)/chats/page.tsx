import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { ChatsList } from "@/features/work/chats-list";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.chats");
  return { title: t("title") };
}

export default async function ChatsPage() {
  const t = await getTranslations("pages.chats");
  return (
    <Page className="max-w-2xl">
      <PageHeader title={t("title")} description={t("description")} />
      <ChatsList />
    </Page>
  );
}
