"use client";

import { useTranslations } from "next-intl";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StyleSwitcher } from "@/features/preferences/style-switcher";
import { ThemeSwitcher } from "@/features/preferences/theme-toggle";

/** The theme in words (the sidebar keeps only a compact theme switch). */
export function AppearanceSection() {
  const t = useTranslations("preferences");
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("appearanceTitle")}</CardTitle>
        <CardDescription>{t("appearanceHint")}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium">{t("theme")}</p>
          <ThemeSwitcher />
        </div>
        <div className="flex flex-col gap-2 sm:col-span-2">
          <p className="text-sm font-medium">{t("styles.label")}</p>
          <StyleSwitcher />
        </div>
      </CardContent>
    </Card>
  );
}
