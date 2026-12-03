"use client";

import { useTranslations } from "next-intl";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EpisodesPanel } from "@/features/memory/episodes-panel";
import { MemoryPanel } from "@/features/memory/memory-panel";

/** Settings → Memory: what every agent knows about the owner, shared project notes, and the
 * episodes of the owner's life (events). */
export function MemorySection() {
  const t = useTranslations("memory");
  const te = useTranslations("episodes");
  return (
    <>
      <Card id="memory">
        <CardHeader>
          <CardTitle>{t("sharedTitle")}</CardTitle>
          <CardDescription>{t("sharedDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <MemoryPanel scope={{ shared: true }} />
        </CardContent>
      </Card>
      <Card id="episodes">
        <CardHeader>
          <CardTitle>{te("sectionTitle")}</CardTitle>
          <CardDescription>{te("sectionDescription")}</CardDescription>
        </CardHeader>
        <CardContent>
          <EpisodesPanel />
        </CardContent>
      </Card>
    </>
  );
}
