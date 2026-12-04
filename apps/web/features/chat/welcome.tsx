"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/features/mascot/empty-state";
import { PixelCow } from "@/features/mascot/pixel-cow";
import { authKeys, getMe } from "@/lib/api/auth";
import { cn } from "@/lib/utils";

import { TurnOnProvider, useOffProvider } from "./provider-off";

/** The top of an empty chat: a greeting — or, without any AI model, the one thing to do first. */
export function ChatWelcome({ noModels, className }: { noModels: boolean; className?: string }) {
  const t = useTranslations("chat");
  const me = useQuery({ queryKey: authKeys.me, queryFn: ({ signal }) => getMe(signal) });
  const name = me.data ? me.data.user.address_as || me.data.user.display_name || me.data.user.username : "";
  const off = useOffProvider(noModels);

  if (off) {
    return (
      <EmptyState
        title={t("providerOff", { name: off.name })}
        hint={t("providerOffHint")}
        mood="sad"
        className={cn("py-2", className)}
        action={
          <div className="mt-2 flex flex-wrap justify-center gap-2">
            <TurnOnProvider provider={off} />
            <Button asChild variant="outline">
              <Link href="/settings/ai">{t("providerSettings")}</Link>
            </Button>
          </div>
        }
      />
    );
  }
  if (noModels) {
    return (
      <EmptyState
        title={t("noModels")}
        hint={t("noModelsHint")}
        mood="sad"
        className={cn("py-2", className)}
        action={
          <Button asChild className="mt-2">
            <Link href="/settings/ai">{t("openSettings")}</Link>
          </Button>
        }
      />
    );
  }
  return (
    <div className={cn("flex flex-col items-center gap-3 text-center", className)}>
      <PixelCow mood="happy" size={64} interactive />
      <h2 className="font-pixel text-2xl sm:text-3xl">{name ? t("greeting", { name }) : t("greetingNoName")}</h2>
      <p className="max-w-md text-sm text-muted-foreground">{t("emptyHint")}</p>
    </div>
  );
}
