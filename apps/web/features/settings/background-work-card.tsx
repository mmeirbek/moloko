"use client";

import type { OwnerSettingsIn } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { getOwnerSettings, ownerSettingsKeys, updateOwnerSettings } from "@/lib/api/owner-settings";
import { listAllModels, providerKeys } from "@/lib/api/providers";

const MODEL_JOBS = [
  "chat_summary_model",
  "memory_learn_model",
  "memory_sleep_model",
  "projects_model",
  "outreach_model",
  "chess_coach_model",
  "chess_review_model",
  "video_script_model",
  "chat_voice_model",
] as const;
const SWITCHES = [
  "chat_auto_handoff",
  "projects_auto_enabled",
  "chat_recall_enabled",
  "chat_github_tools",
  "memory_episodes",
  "profile_enabled",
  "chess_coach_enabled",
  "chess_review_enabled",
] as const;
const TTL_PRESETS = [15, 30, 60, 120, 240, 720, 1440, 4320, 10080];

const SELECT = "h-11 w-full min-w-0 bg-background px-2 text-base md:text-sm pixel-frame pixel-sunken";

function useOwnerSettings() {
  return useQuery({ queryKey: ownerSettingsKeys.all, queryFn: ({ signal }) => getOwnerSettings(signal) });
}

/** Where a value comes from: the server's .env or the owner's own choice. */
function Source({ mine }: { mine: boolean }) {
  const t = useTranslations("ownerSettings");
  return (
    <span className={mine ? "text-xs font-medium text-primary" : "text-xs text-muted-foreground"}>
      {mine ? t("mine") : t("fromServer")}
    </span>
  );
}

function useDuration() {
  const t = useTranslations("ownerSettings");
  return (minutes: number) =>
    minutes % 1440 === 0
      ? t("days", { count: minutes / 1440 })
      : minutes % 60 === 0
        ? t("hours", { count: minutes / 60 })
        : t("minutes", { count: minutes });
}

/** Settings → AI models: which model does each background job, and the switches that otherwise live in .env. */
export function BackgroundWorkCard() {
  const t = useTranslations("ownerSettings");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const data = useOwnerSettings().data;
  const models = useQuery({ queryKey: providerKeys.models, queryFn: ({ signal }) => listAllModels(signal) });
  const save = useMutation({
    mutationFn: (body: OwnerSettingsIn) => updateOwnerSettings(body),
    onSuccess: (fresh) => {
      queryClient.setQueryData(ownerSettingsKeys.all, fresh);
      // The paid-keys switch changes what the providers list allows.
      void queryClient.invalidateQueries({ queryKey: providerKeys.policy });
    },
  });
  const duration = useDuration();
  if (!data) return null;
  const names = [...new Set((models.data ?? []).filter((m) => m.enabled).map((m) => m.model))].sort();
  const busy = save.isPending;
  const ttl = data.approval_ttl_minutes;
  const paid = data.allow_paid_api_keys;
  return (
    <Card data-testid="background-work">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <section className="flex flex-col gap-4">
          <h3 className="text-sm font-semibold">{t("models")}</h3>
          {MODEL_JOBS.map((key) => {
            const choice = data.models[key];
            if (!choice) return null;
            const options = choice.mine && !names.includes(choice.value) ? [choice.value, ...names] : names;
            return (
              <div key={key} className="flex flex-col gap-1.5">
                <div className="flex flex-wrap items-baseline justify-between gap-x-2">
                  <label htmlFor={`bg-${key}`} className="text-sm font-medium">
                    {t(`job.${key}.label`)}
                  </label>
                  <Source mine={choice.mine} />
                </div>
                <select
                  id={`bg-${key}`}
                  className={SELECT}
                  value={choice.mine ? choice.value : ""}
                  disabled={busy}
                  onChange={(e) => save.mutate({ [key]: e.target.value || null })}
                >
                  <option value="">{t("asServer", { value: choice.server || t("chain") })}</option>
                  {options.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-muted-foreground">{t(`job.${key}.hint`)}</p>
              </div>
            );
          })}
        </section>

        <section className="flex flex-col gap-4 border-t pt-4">
          <h3 className="text-sm font-semibold">{t("switches")}</h3>
          {SWITCHES.map((key) => {
            const choice = data.switches[key];
            if (!choice) return null;
            return (
              <Switch
                key={key}
                id={`bg-${key}`}
                label={t(`switch.${key}.label`)}
                hint={t(`switch.${key}.hint`)}
                checked={choice.value}
                mine={choice.mine}
                server={choice.server}
                disabled={busy}
                onChange={(on) => save.mutate({ [key]: on })}
                onReset={() => save.mutate({ [key]: null })}
              />
            );
          })}
        </section>

        <section className="flex flex-col gap-1.5 border-t pt-4">
          <div className="flex flex-wrap items-baseline justify-between gap-x-2">
            <label htmlFor="bg-approval-ttl" className="text-sm font-semibold">
              {t("approvalTtl")}
            </label>
            <Source mine={ttl.mine} />
          </div>
          <select
            id="bg-approval-ttl"
            className={SELECT}
            value={ttl.mine ? String(ttl.value) : ""}
            disabled={busy}
            onChange={(e) => save.mutate({ approval_ttl_minutes: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">{t("asServer", { value: duration(ttl.server) })}</option>
            {[...new Set([...TTL_PRESETS, ...(ttl.mine ? [ttl.value] : [])])]
              .filter((m) => m >= ttl.min && m <= ttl.max)
              .sort((a, b) => a - b)
              .map((m) => (
                <option key={m} value={m}>
                  {duration(m)}
                </option>
              ))}
          </select>
          <p className="text-xs text-muted-foreground">{t("approvalTtlHint")}</p>
        </section>

        <section className="border-t pt-4">
          <Switch
            id="bg-paid-keys"
            label={t("paidKeys")}
            hint={paid.server ? t("paidKeysHint") : t("paidKeysForbidden")}
            checked={paid.value}
            mine={paid.mine}
            server={paid.server}
            disabled={busy || !paid.server}
            // "On" is the server's value: the owner can only switch paid keys off.
            onChange={(on) => save.mutate({ allow_paid_api_keys: on ? null : false })}
          />
        </section>

        {save.error && (
          <p role="alert" className="text-sm text-destructive">
            {toMessage(save.error).message}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function Switch(props: {
  id: string;
  label: string;
  hint: string;
  checked: boolean;
  mine: boolean;
  server: boolean;
  disabled: boolean;
  onChange: (on: boolean) => void;
  onReset?: () => void;
}) {
  const t = useTranslations("ownerSettings");
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={props.id} className="flex min-h-11 items-center gap-3 text-sm">
        <input
          id={props.id}
          type="checkbox"
          className="size-5 shrink-0"
          checked={props.checked}
          disabled={props.disabled}
          onChange={(e) => props.onChange(e.target.checked)}
        />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="font-medium">{props.label}</span>
          <span className="text-xs text-muted-foreground">{props.hint}</span>
        </span>
      </label>
      <div className="flex flex-wrap items-center gap-2 pl-8">
        <Source mine={props.mine} />
        {props.mine && props.onReset && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="min-h-11 md:min-h-8"
            disabled={props.disabled}
            onClick={props.onReset}
          >
            {t("reset")} ({props.server ? t("on") : t("off")})
          </Button>
        )}
      </div>
    </div>
  );
}

/** Settings → System: values only the server's .env changes, read-only. */
export function ServerOnlyCard() {
  const t = useTranslations("ownerSettings.server");
  const data = useOwnerSettings().data?.server_only;
  if (!data) return null;
  const rows: [string, string][] = [
    [t("backupHour"), t("backupHourValue", { hour: String(data.backup_hour_utc).padStart(2, "0") })],
    [
      t("workspaceTtl"),
      data.workspace_task_ttl_days ? t("workspaceDays", { count: data.workspace_task_ttl_days }) : t("workspaceKept"),
    ],
    [t("outreach"), data.outreach_enabled ? t("allowed") : t("forbidden")],
    [t("memoryLearn"), data.memory_learn_enabled ? t("allowed") : t("forbidden")],
  ];
  return (
    <Card data-testid="server-only-settings">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col gap-2 text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="flex flex-wrap justify-between gap-x-3">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="font-medium">{value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}
