import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { PageHeader } from "@/components/layout/page-header";
import { AgentPalette } from "@/features/agents/agent-palette";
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
      <AgentsPanel types={["autonomous", "orchestrator"]} />
      <AgentPalette className="mt-8" />
    </>
  );
}
