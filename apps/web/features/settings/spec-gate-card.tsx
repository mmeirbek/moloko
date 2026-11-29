"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { codingKeys, getSpecGate, setSpecGate } from "@/lib/api/coding";

/** Settings → Agents (Sprint 18): coding plans wait for the owner's yes before any code. */
export function SpecGateCard() {
  const t = useTranslations("tasks.planApproval");
  const queryClient = useQueryClient();
  const gate = useQuery({ queryKey: codingKeys.gate, queryFn: ({ signal }) => getSpecGate(signal) });
  const save = useMutation({
    mutationFn: (on: boolean) => setSpecGate(on),
    onSuccess: (data) => queryClient.setQueryData(codingKeys.gate, data),
  });
  return (
    <Card id="spec-gate">
      <CardHeader>
        <CardTitle>{t("settingsTitle")}</CardTitle>
        <CardDescription>{t("settingsDescription")}</CardDescription>
      </CardHeader>
      <CardContent>
        {gate.data && (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={gate.data.enabled}
              disabled={!gate.data.available || save.isPending}
              onChange={(e) => save.mutate(e.target.checked)}
            />
            {t("settingsSwitch")}
          </label>
        )}
      </CardContent>
    </Card>
  );
}
