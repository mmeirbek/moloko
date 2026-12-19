"use client";

import type { ModelOut, OwnerSettingsIn } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { getOwnerSettings, ownerSettingsKeys, updateOwnerSettings } from "@/lib/api/owner-settings";
import { profileKeys } from "@/lib/api/profile";
import { listAllModels, providerKeys } from "@/lib/api/providers";

/** Under «Дополнительно»; the profile's own switch sits on the profile card. */
const SWITCHES = [
  "chat_auto_handoff",
  "projects_auto_enabled",
  "chat_recall_enabled",
  "chat_github_tools",
  "memory_episodes",
  "chess_coach_enabled",
  "chess_review_enabled",
] as const;
type SwitchKey = (typeof SWITCHES)[number] | "profile_enabled";
const TTL_PRESETS = [15, 30, 60, 120, 240, 720, 1440, 4320, 10080];

const SELECT = "h-11 w-full min-w-0 bg-background px-2 text-base md:text-sm card-frame";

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

function useSave() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: OwnerSettingsIn) => updateOwnerSettings(body),
    onSuccess: (fresh) => {
      queryClient.setQueryData(ownerSettingsKeys.all, fresh);
      // The paid-keys switch changes what the providers list allows; the profile switch, the profile.
      void queryClient.invalidateQueries({ queryKey: providerKeys.policy });
      void queryClient.invalidateQueries({ queryKey: profileKeys.all });
    },
  });
}

function SaveError({ error }: { error: Error | null }) {
  const toMessage = useErrorMessage();
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-destructive">
      {toMessage(error).message}
    </p>
  );
}

const paid = (m: ModelOut) => Number(m.input_price_per_mtok ?? 0) > 0 || Number(m.output_price_per_mtok ?? 0) > 0;

/** Settings → AI models: the one model for everything moloko does by itself, and the paid-keys switch. */
export function BackgroundModelCard() {
  const t = useTranslations("ownerSettings");
  const data = useOwnerSettings().data;
  const models = useQuery({ queryKey: providerKeys.models, queryFn: ({ signal }) => listAllModels(signal) });
  const save = useSave();
  if (!data) return null;
  const enabled = (models.data ?? []).filter((m) => m.enabled);
  const byName = new Map<string, ModelOut>();
  for (const m of enabled) if (!byName.has(m.model) || paid(m)) byName.set(m.model, m);
  const names = [...byName.keys()].sort();
  const choice = data.background_model;
  const options = choice.mine && !names.includes(choice.value) ? [choice.value, ...names] : names;
  const now = byName.get(choice.value);
  const busy = save.isPending;
  const keys = data.allow_paid_api_keys;
  return (
    <Card data-testid="background-model">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <div className="flex flex-col gap-1.5">
          <div className="flex flex-wrap items-baseline justify-between gap-x-2">
            <label htmlFor="bg-background_model" className="text-sm font-medium">
              {t("model")}
            </label>
            <Source mine={choice.mine} />
          </div>
          <select
            id="bg-background_model"
            className={SELECT}
            value={choice.mine ? choice.value : ""}
            disabled={busy}
            onChange={(e) => save.mutate({ background_model: e.target.value || null })}
          >
            <option value="">{t("asServer", { value: choice.server || t("chatOrDefault") })}</option>
            {options.map((name) => {
              const m = byName.get(name);
              return (
                <option key={name} value={name}>
                  {m && paid(m)
                    ? t("priced", { name, input: Number(m.input_price_per_mtok ?? 0), output: Number(m.output_price_per_mtok ?? 0) })
                    : name}
                </option>
              );
            })}
          </select>
          <p className="text-xs text-muted-foreground" data-testid="background-model-cost">
            {now && paid(now) ? t("paidModel") : t("money")}
          </p>
        </div>
        <section className="border-t pt-4">
          <Switch
            id="bg-paid-keys"
            label={t("paidKeys")}
            hint={keys.server ? t("paidKeysHint") : t("paidKeysForbidden")}
            checked={keys.value}
            mine={keys.mine}
            server={keys.server}
            disabled={busy || !keys.server}
            // "On" is the server's value: the owner can only switch paid keys off.
            onChange={(on) => save.mutate({ allow_paid_api_keys: on ? null : false })}
          />
        </section>
        <SaveError error={save.error} />
      </CardContent>
    </Card>
  );
}

/** One of the owner's switches on its own (the profile card shows its on/off). */
export function OwnerSwitch({ field }: { field: SwitchKey }) {
  const t = useTranslations("ownerSettings");
  const choice = useOwnerSettings().data?.switches[field];
  const save = useSave();
  if (!choice) return null;
  return (
    <div className="flex flex-col gap-1">
      <Switch
        id={`bg-${field}`}
        label={t(`switch.${field}.label`)}
        hint={t(`switch.${field}.hint`)}
        checked={choice.value}
        mine={choice.mine}
        server={choice.server}
        disabled={save.isPending}
        onChange={(on) => save.mutate({ [field]: on })}
        onReset={() => save.mutate({ [field]: null })}
      />
      <SaveError error={save.error} />
    </div>
  );
}

/** Settings → AI models → «Дополнительно»: what moloko does by itself, and how long an approval waits. */
export function OwnerSwitchesCard() {
  const t = useTranslations("ownerSettings");
  const data = useOwnerSettings().data;
  const save = useSave();
  const duration = useDuration();
  if (!data) return null;
  const busy = save.isPending;
  const ttl = data.approval_ttl_minutes;
  return (
    <Card data-testid="owner-switches">
      <CardHeader>
        <CardTitle>{t("switches")}</CardTitle>
        <CardDescription>{t("switchesDescription")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <section className="flex flex-col gap-4">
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
        <SaveError error={save.error} />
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
