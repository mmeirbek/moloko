"use client";

import type { OutreachOut, OutreachSettings } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import {
  checkNow,
  connectTelegram,
  digestNow,
  disconnectTelegram,
  getOutreach,
  outreachKeys,
  saveOutreach,
} from "@/lib/api/outreach";

import { outreachToSave } from "./outreach-save";
import { browserZone, zoneToAdopt } from "./time-zone";

/** The server's defaults (app/outreach/settings.py), for fields the API leaves out. */
const DEFAULTS: Required<OutreachSettings> = {
  enabled: true,
  timezone: "UTC",
  timezone_chosen: false,
  interval_minutes: 60,
  quiet_start: "22:00",
  quiet_end: "08:00",
  daily_cap: 3,
  digest_enabled: true,
  digest_time: "08:30",
  telegram: false,
  pause_until: null,
};
const todayIn = (zone: string) => new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());

function Telegram({ data }: { data: OutreachOut }) {
  const t = useTranslations("outreach.telegram");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [token, setToken] = useState("");
  const connect = useMutation({
    mutationFn: () => connectTelegram(token.trim()),
    onSuccess: (out) => {
      setToken("");
      queryClient.setQueryData(outreachKeys.all, out);
    },
  });
  const disconnect = useMutation({
    mutationFn: disconnectTelegram,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: outreachKeys.all }),
  });
  const tg = data.telegram;
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-dashed p-3 text-sm" data-testid="outreach-telegram">
      <p className="font-medium">{t("title")}</p>
      {tg.connected && tg.conflict && (
        <p role="alert" className="text-xs text-destructive" data-testid="outreach-telegram-conflict">
          {t("conflict")}
        </p>
      )}
      {(!tg.connected || tg.conflict) && (
        <>
          {!tg.connected && <p className="text-xs text-muted-foreground">{t("how")}</p>}
          <Label htmlFor={`${uid}-token`}>{t("token")}</Label>
          <div className="flex gap-2">
            <Input
              id={`${uid}-token`}
              type="password"
              autoComplete="off"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="123456:ABC…"
            />
            <Button disabled={token.trim().length < 20 || connect.isPending} onClick={() => connect.mutate()}>
              {t("connect")}
            </Button>
          </div>
        </>
      )}
      {tg.connected && !tg.linked && tg.link_code && (
        <p>
          {t("link", { bot: tg.bot ?? "" })}{" "}
          <code className="bg-muted px-1.5 py-0.5">/start {tg.link_code}</code>
        </p>
      )}
      {tg.connected && tg.linked && <p>{t("linked", { bot: tg.bot ?? "" })}</p>}
      {tg.connected && (
        <Button
          variant="ghost"
          size="sm"
          className="self-start"
          disabled={disconnect.isPending}
          onClick={() => disconnect.mutate()}
        >
          {t("disconnect")}
        </Button>
      )}
      {(connect.error ?? disconnect.error) && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage((connect.error ?? disconnect.error)!).message}
        </p>
      )}
    </div>
  );
}

function Form({ data }: { data: OutreachOut }) {
  const t = useTranslations("outreach");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [opened] = useState<Required<OutreachSettings>>(() => ({
    ...DEFAULTS,
    ...data.settings,
    pause_until: data.settings.pause_until ?? null,
  }));
  const [edited, setS] = useState<Required<OutreachSettings>>(() => ({
    ...opened,
    // Still the default UTC: show this device's zone (the app saves it on opening too).
    timezone: zoneToAdopt(data.settings, browserZone()) ?? data.settings.timezone ?? "UTC",
  }));
  const save = useMutation({
    // A zone typed here is the owner's choice: the app never replaces it with the device's.
    mutationFn: (next: Required<OutreachSettings>) =>
      saveOutreach({ ...next, timezone_chosen: next.timezone_chosen || next.timezone !== data.settings.timezone }),
    onSuccess: (out) => queryClient.setQueryData(outreachKeys.all, out),
  });
  // What the form shows and Save sends: the owner's edits over the server's latest values.
  const s = outreachToSave(opened, edited, data.settings);
  const [ran, setRan] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: (what: "check" | "digest") => (what === "check" ? checkNow() : digestNow()),
    onSuccess: (out) => setRan(out.sent ? t("ranSent") : t("ranSilent")),
  });
  const set = <K extends keyof OutreachSettings>(key: K, value: Required<OutreachSettings>[K]) =>
    setS((v) => ({ ...v, [key]: value }));
  const pausedToday = s.pause_until != null && s.pause_until >= todayIn(s.timezone);
  const disabled = !data.available;

  return (
    <div className="flex flex-col gap-3 text-sm">
      {!data.available && <p className="text-muted-foreground">{t("serverOff")}</p>}
      <label className="flex items-center gap-2 font-medium">
        <input
          type="checkbox"
          checked={s.enabled}
          disabled={disabled}
          onChange={(e) => set("enabled", e.target.checked)}
          data-testid="outreach-enabled"
        />
        {t("enabled")}
      </label>
      <p className="text-xs text-muted-foreground">{t("enabledHint")}</p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 [&>*]:min-w-0">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-interval`}>{t("interval")}</Label>
          <select
            id={`${uid}-interval`}
            value={s.interval_minutes}
            onChange={(e) => set("interval_minutes", Number(e.target.value))}
            className="h-10 w-full min-w-0 bg-background px-2 pixel-frame pixel-sunken"
          >
            {[30, 60, 120, 240, 480].map((m) => (
              <option key={m} value={m}>
                {t("everyMinutes", { count: m })}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-cap`}>{t("cap")}</Label>
          <Input
            id={`${uid}-cap`}
            type="number"
            min={0}
            max={20}
            value={s.daily_cap}
            onChange={(e) => set("daily_cap", Math.max(0, Math.min(20, Number(e.target.value) || 0)))}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label>{t("quiet")}</Label>
          <div className="flex items-center gap-2">
            <Input type="time" value={s.quiet_start} onChange={(e) => set("quiet_start", e.target.value)} aria-label={t("quietFrom")} />
            <span>–</span>
            <Input type="time" value={s.quiet_end} onChange={(e) => set("quiet_end", e.target.value)} aria-label={t("quietTo")} />
          </div>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-tz`}>{t("timezone")}</Label>
          <Input id={`${uid}-tz`} value={s.timezone} onChange={(e) => set("timezone", e.target.value.trim())} />
          <p className="text-xs text-muted-foreground">{t("timezoneHint")}</p>
        </div>
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.digest_enabled} onChange={(e) => set("digest_enabled", e.target.checked)} />
        {t("digest")}
        <Input
          type="time"
          className="w-28"
          value={s.digest_time}
          onChange={(e) => set("digest_time", e.target.value)}
          aria-label={t("digestTime")}
        />
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={s.telegram}
          disabled={!data.telegram.linked}
          onChange={(e) => set("telegram", e.target.checked)}
        />
        {t("toTelegram")}
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={pausedToday}
          onChange={(e) => set("pause_until", e.target.checked ? todayIn(s.timezone) : null)}
        />
        {t("pauseToday")}
      </label>
      <div className="flex flex-wrap gap-2">
        <Button disabled={disabled || save.isPending} onClick={() => save.mutate(s)}>
          {t("save")}
        </Button>
        <Button variant="outline" disabled={disabled || run.isPending} onClick={() => run.mutate("check")}>
          {t("checkNow")}
        </Button>
        <Button variant="outline" disabled={disabled || run.isPending} onClick={() => run.mutate("digest")}>
          {t("digestNow")}
        </Button>
      </div>
      {ran && <p className="text-xs text-muted-foreground">{ran}</p>}
      {(save.error ?? run.error) && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage((save.error ?? run.error)!).message}
        </p>
      )}
      <Telegram data={data} />
    </div>
  );
}

/** Settings → Notifications: moloko writes first (Sprint 14). */
export function OutreachSection() {
  const t = useTranslations("outreach");
  const format = useFormatter();
  const outreach = useQuery({ queryKey: outreachKeys.all, queryFn: ({ signal }) => getOutreach(signal) });
  const d = outreach.data;
  return (
    <Card id="outreach">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {outreach.isPending && <LoadingState />}
        {outreach.isError && !d && <ErrorState error={outreach.error} onRetry={() => outreach.refetch()} />}
        {d && (
          <>
            <p className="text-xs text-muted-foreground">
              {t("status", { sent: d.sent_today, cap: d.settings.daily_cap ?? DEFAULTS.daily_cap })}
              {d.last_check_at &&
                ` · ${t("lastCheck", { date: format.dateTime(new Date(d.last_check_at), { dateStyle: "short", timeStyle: "short" }) })}`}
              {d.conversation_id && (
                <>
                  {" · "}
                  <Link className="underline" href={`/chat/${d.conversation_id}`}>
                    {t("openChat")}
                  </Link>
                </>
              )}
            </p>
            <Form data={d} />
          </>
        )}
      </CardContent>
    </Card>
  );
}
