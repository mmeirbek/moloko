import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { ArrowLeft } from "@/components/icons";
import { Page } from "@/components/layout/page";
import { FullAccessForAllCard } from "@/features/agents/agent-full-access";
import { AiServicesSection } from "@/features/settings/ai-services-section";
import { AppearanceSection } from "@/features/settings/appearance-section";
import { BackupsSection } from "@/features/settings/backups-section";
import { BackgroundWorkCard, ServerOnlyCard } from "@/features/settings/background-work-card";
import { CardBoundary } from "@/features/settings/card-boundary";
import { MascotSection } from "@/features/settings/mascot-section";
import { HelpSection } from "@/features/settings/help-section";
import { MemorySection } from "@/features/settings/memory-section";
import { PersonasSection } from "@/features/settings/personas-section";
import { ProfileSection } from "@/features/settings/profile-section";
import { SpecGateCard } from "@/features/settings/spec-gate-card";
import { OutreachSection } from "@/features/settings/outreach-section";
import { NotificationsSection } from "@/features/settings/notifications-section";
import { PasskeysCard } from "@/features/settings/passkeys-card";
import { ProvidersSection } from "@/features/settings/providers-section";
import { isSection, SECTIONS, type SectionId } from "@/features/settings/sections";
import { SessionLifetimeCard } from "@/features/settings/session-lifetime";
import { GitHubSection } from "@/features/integrations/github-section";
import { IdeSection } from "@/features/integrations/ide-section";
import { McpSection } from "@/features/integrations/mcp-section";
import { SandboxSection } from "@/features/integrations/sandbox-section";
import { SkillsSection } from "@/features/integrations/skills-section";
import { ToolsSection } from "@/features/integrations/tools-section";
import { WorkspacesSection } from "@/features/integrations/workspaces-section";
import { KillSwitchCard } from "@/features/system/kill-switch";
import { AccountCard, SystemStatus } from "@/features/system/system-status";

type Params = { params: Promise<{ section: string }> };

export function generateStaticParams() {
  return SECTIONS.map((section) => ({ section }));
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { section } = await params;
  const t = await getTranslations("pages.settings");
  return { title: isSection(section) ? t(`sections.${section}.title`) : t("title") };
}

const CONTENT: Record<SectionId, () => ReactNode> = {
  ai: () => (
    <>
      <CardBoundary><ProvidersSection /></CardBoundary>
      <CardBoundary><AiServicesSection /></CardBoundary>
      <CardBoundary><BackgroundWorkCard /></CardBoundary>
    </>
  ),
  notifications: () => (
    <>
      <CardBoundary><NotificationsSection /></CardBoundary>
      <CardBoundary><OutreachSection /></CardBoundary>
    </>
  ),
  agents: () => (
    <>
      <CardBoundary><FullAccessForAllCard /></CardBoundary>
      <CardBoundary><KillSwitchCard /></CardBoundary>
      <CardBoundary><SpecGateCard /></CardBoundary>
      <CardBoundary><PersonasSection /></CardBoundary>
    </>
  ),
  // What moloko knows about the owner: the profile every chat sees, the rules, the memory (owner, 2026-12-05).
  memory: () => (
    <>
      <CardBoundary><ProfileSection /></CardBoundary>
      <CardBoundary><HelpSection /></CardBoundary>
      <CardBoundary><MemorySection /></CardBoundary>
    </>
  ),
  // Was its own page (/integrations redirects here): what the owner connects first, housekeeping after it.
  integrations: () => (
    <>
      <CardBoundary><GitHubSection /></CardBoundary>
      <CardBoundary><McpSection /></CardBoundary>
      <CardBoundary><IdeSection /></CardBoundary>
      <CardBoundary><SkillsSection /></CardBoundary>
      <CardBoundary><ToolsSection /></CardBoundary>
      <CardBoundary><SandboxSection /></CardBoundary>
      <CardBoundary><WorkspacesSection /></CardBoundary>
    </>
  ),
  appearance: () => (
    <>
      <CardBoundary><AppearanceSection /></CardBoundary>
      <CardBoundary><MascotSection /></CardBoundary>
    </>
  ),
  system: () => (
    <>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <CardBoundary><SystemStatus /></CardBoundary>
        <CardBoundary><AccountCard /></CardBoundary>
      </div>
      <CardBoundary><SessionLifetimeCard /></CardBoundary>
      <CardBoundary><PasskeysCard /></CardBoundary>
      <CardBoundary><BackupsSection /></CardBoundary>
      <CardBoundary><ServerOnlyCard /></CardBoundary>
    </>
  ),
};

/** One section of the settings on its own page, with the way back to the list. */
export default async function SettingsSectionPage({ params }: Params) {
  const { section } = await params;
  if (!isSection(section)) notFound();
  const t = await getTranslations("pages.settings");
  return (
    <Page className="max-w-3xl">
      <Link href="/settings" className="mb-1 inline-flex min-h-11 items-center gap-1 text-sm font-medium text-sky hover:opacity-80">
        <ArrowLeft className="size-4" /> {t("title")}
      </Link>
      <section aria-labelledby="section-title" className="flex flex-col gap-4" data-testid={`settings-${section}`}>
        <div className="flex flex-col gap-1">
          <h1 id="section-title" className="text-[1.75rem] leading-tight font-bold tracking-tight md:text-3xl">
            {t(`sections.${section}.title`)}
          </h1>
          <p className="text-sm text-muted-foreground">{t(`sections.${section}.hint`)}</p>
        </div>
        {CONTENT[section]()}
      </section>
    </Page>
  );
}
