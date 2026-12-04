"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { listAllModels, listProviders, providerKeys, updateProvider } from "@/lib/api/providers";

export type OffProvider = { id: string; name: string };

/**
 * Without a usable model: the switched-off provider whose models are on, if there is one. Then
 * the fix is «turn it on», not «connect a model» (a signed-in Claude Code the owner switched off
 * looked like no model at all). `connect_signed_in` respects that switch, so only the owner can
 * turn it back on.
 */
export function useOffProvider(noModels: boolean): OffProvider | null {
  const providers = useQuery({ queryKey: providerKeys.list, queryFn: ({ signal }) => listProviders(signal), enabled: noModels });
  const models = useQuery({ queryKey: providerKeys.models, queryFn: ({ signal }) => listAllModels(signal), enabled: noModels });
  if (!noModels || !providers.data || !models.data) return null;
  const off = providers.data.find((p) => !p.enabled && models.data.some((m) => m.provider_id === p.id && m.enabled));
  return off ? { id: off.id, name: off.name } : null;
}

/** «Включить Claude Code»: switches the provider on and refreshes every model list. */
export function TurnOnProvider({ provider, onDone, size }: { provider: OffProvider; onDone?: () => void; size?: "sm" }) {
  const t = useTranslations("chat");
  const qc = useQueryClient();
  const turnOn = useMutation({
    mutationFn: () => updateProvider(provider.id, { enabled: true }),
    onSuccess: async () => {
      await Promise.all([qc.invalidateQueries({ queryKey: ["models"] }), qc.invalidateQueries({ queryKey: providerKeys.list })]);
      onDone?.();
    },
  });
  return (
    <Button size={size} disabled={turnOn.isPending} onClick={() => turnOn.mutate()} data-testid="provider-turn-on">
      {t("providerTurnOn", { name: provider.name })}
    </Button>
  );
}
