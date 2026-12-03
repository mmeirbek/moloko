"use client";

import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";
import { inMobileApp, postToShell } from "@/lib/shell";

const noSubscribe = () => () => {};

/** In the phone app only: back to its server address screen. */
export function MobileAppServer() {
  const t = useTranslations("preferences.mobileApp");
  const inApp = useSyncExternalStore(noSubscribe, () => inMobileApp(), () => false);
  if (!inApp) return null;
  return (
    <div className="flex flex-col gap-2 sm:col-span-2">
      <p className="text-sm font-medium">{t("title")}</p>
      <p className="text-sm text-muted-foreground">{t("hint")}</p>
      <Button type="button" variant="outline" className="self-start" onClick={() => postToShell({ type: "setup" })}>
        {t("change")}
      </Button>
    </div>
  );
}
