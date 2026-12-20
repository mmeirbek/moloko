import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { ProjectsList } from "@/features/projects/projects-list";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("projects");
  return { title: t("title") };
}

export default async function ProjectsPage() {
  const t = await getTranslations("projects");
  return (
    <Page className="max-w-2xl">
      <PageHeader title={t("title")} description={t("hint")} />
      <ProjectsList />
    </Page>
  );
}
