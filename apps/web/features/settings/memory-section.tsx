"use client";

import { useTranslations } from "next-intl";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EpisodesPanel } from "@/features/memory/episodes-panel";
import { MemoryPanel } from "@/features/memory/memory-panel";
import { SleepJournalPanel } from "@/features/memory/sleep-journal-panel";

/** Settings → Memory: what every agent knows about the owner (with the learning switch). */
export function SharedMemoryCard() {
  const t = useTranslations("memory");
  return (
    <Card id="memory">
      <CardHeader>
        <CardTitle>{t("sharedTitle")}</CardTitle>
        <CardDescription>{t("sharedDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        <MemoryPanel scope={{ shared: true }} />
      </CardContent>
    </Card>
  );
}

/** Settings → Memory → «Дополнительно»: the episodes of the owner's life, and what the nightly
 * tidy-up changed. */
export function MemoryMoreCards() {
  const te = useTranslations("episodes");
  const ts = useTranslations("sleep");
  return (
    <>
      <Card id="episodes">
        <CardHeader>
          <CardTitle>{te("sectionTitle")}</CardTitle>
          <CardDescription>{te("sectionDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <EpisodesPanel />
        </CardContent>
      </Card>
      <Card id="memory-sleep">
        <CardHeader>
          <CardTitle>{ts("sectionTitle")}</CardTitle>
          <CardDescription>{ts("sectionDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <SleepJournalPanel />
        </CardContent>
      </Card>
    </>
  );
}
