import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { PageHeader } from "@/components/layout/page-header";
import { PlannerView } from "@/features/planner/planner-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.schedules");
  return { title: t("title") };
}

/** The owner's day planner (#126); the agents' scheduled tasks are its "Agents" tab. The old
 * /schedules redirects here (the menu entry moves with the navigation work). */
export default async function SchedulesPage() {
  const t = await getTranslations("pages.schedules");
  return (
    <Page className="max-w-2xl">
      <PageHeader title={t("title")} description={t("description")} />
      <PlannerView />
    </Page>
  );
}
