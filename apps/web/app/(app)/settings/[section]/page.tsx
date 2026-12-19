import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { ArrowLeft } from "@/components/icons";
import { Page } from "@/components/layout/page";
import { AiServicesSection } from "@/features/settings/ai-services-section";
import { AppearanceSection } from "@/features/settings/appearance-section";
import { BackupsSection } from "@/features/settings/backups-section";
import { CardBoundary } from "@/features/settings/card-boundary";
import { Collapsed } from "@/features/settings/collapsed";
import { HelpSection } from "@/features/settings/help-section";
import { MemoryMoreCards, SharedMemoryCard } from "@/features/settings/memory-section";
import { BackgroundModelCard, OwnerSwitchesCard, ServerOnlyCard } from "@/features/settings/owner-settings-cards";
import { PersonasSection } from "@/features/settings/personas-section";
import { ProfileSection } from "@/features/settings/profile-section";
import { OutreachSection } from "@/features/settings/outreach-section";
import { NotificationsSection } from "@/features/settings/notifications-section";
import { PasskeysCard } from "@/features/settings/passkeys-card";
import { ApiProvidersCard, ModelsCard, SignInCards } from "@/features/settings/providers-section";
import { FreeProvidersSection } from "@/features/settings/free-providers";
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

type T = (key: string) => string;

/** Everything besides the essentials, closed until the owner opens it. */
function More({ t, children }: { t: T; children: ReactNode }) {
  return (
    <Collapsed title={t("more")} hint={t("moreHint")} testId="settings-more">
      {children}
    </Collapsed>
  );
}

/*
 * Each section: what the owner needs up front, the rest under «Дополнительно» (owner,
 * 2026-12-20). Nothing is removed, only regrouped.
 */
const CONTENT: Record<SectionId, (t: T, ti: T) => ReactNode> = {
  ai: (t) => (
    <>
      <CardBoundary><SignInCards /></CardBoundary>
      <CardBoundary><ModelsCard /></CardBoundary>
      <CardBoundary><BackgroundModelCard /></CardBoundary>
      <CardBoundary><ApiProvidersCard /></CardBoundary>
      <More t={t}>
        <CardBoundary><FreeProvidersSection /></CardBoundary>
        <CardBoundary><AiServicesSection /></CardBoundary>
        <CardBoundary><OwnerSwitchesCard /></CardBoundary>
      </More>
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
      <CardBoundary><KillSwitchCard /></CardBoundary>
      <CardBoundary><PersonasSection /></CardBoundary>
    </>
  ),
  // What moloko knows about the owner: the profile every chat sees and the facts (with the
  // learning switch) up front; rules, events and the tidy-up journal behind «Дополнительно».
  memory: (t) => (
    <>
      <CardBoundary><ProfileSection /></CardBoundary>
      <CardBoundary><SharedMemoryCard /></CardBoundary>
      <More t={t}>
        <CardBoundary><HelpSection /></CardBoundary>
        <CardBoundary><MemoryMoreCards /></CardBoundary>
      </More>
    </>
  ),
  // GitHub first; every other integration is one closed row (owner: one simple screen).
  integrations: (_t, ti) => (
    <>
      <CardBoundary><GitHubSection /></CardBoundary>
      <div className="flex flex-col gap-2" data-testid="integrations-more">
        <Collapsed title={ti("mcp")}><CardBoundary><McpSection /></CardBoundary></Collapsed>
        <Collapsed title={ti("ide")}><CardBoundary><IdeSection /></CardBoundary></Collapsed>
        <Collapsed title={ti("skills")}><CardBoundary><SkillsSection /></CardBoundary></Collapsed>
        <Collapsed title={ti("tools")}><CardBoundary><ToolsSection /></CardBoundary></Collapsed>
        <Collapsed title={ti("sandbox")}><CardBoundary><SandboxSection /></CardBoundary></Collapsed>
        <Collapsed title={ti("workspaces")}><CardBoundary><WorkspacesSection /></CardBoundary></Collapsed>
      </div>
    </>
  ),
  appearance: () => <CardBoundary><AppearanceSection /></CardBoundary>,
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
  const ti = await getTranslations("pages.settings.integrationRows");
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
        {CONTENT[section](t as T, ti as T)}
      </section>
    </Page>
  );
}
