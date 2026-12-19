"use client";

import type { HelpPreferenceOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { Check, Pencil, Plus, Trash2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import {
  createHelpPreference,
  decideHelpPreference,
  deleteHelpPreference,
  helpKeys,
  listHelpPreferences,
  updateHelpPreference,
} from "@/lib/api/help";
import { profileKeys } from "@/lib/api/profile";
import { cn } from "@/lib/utils";

const selectClass = "h-9 bg-background px-2 text-sm pixel-frame pixel-sunken";

function useScopeLabel() {
  const t = useTranslations("helpPrefs");
  return (scope: string) => {
    const key = `scopes.${scope}` as Parameters<typeof t>[0];
    return t.has(key) ? t(key) : scope; // a role's key
  };
}

function useRefresh() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: helpKeys.all });
    void queryClient.invalidateQueries({ queryKey: profileKeys.all }); // help_style mirrors the rules
  };
}

function ScopeSelect({ id, value, scopes, onChange }: { id: string; value: string; scopes: string[]; onChange: (v: string) => void }) {
  const scopeLabel = useScopeLabel();
  return (
    <select id={id} value={value} onChange={(e) => onChange(e.target.value)} className={selectClass}>
      {scopes.map((s) => (
        <option key={s} value={s}>
          {scopeLabel(s)}
        </option>
      ))}
    </select>
  );
}

function RuleRow({ pref, scopes, max }: { pref: HelpPreferenceOut; scopes: string[]; max: number }) {
  const t = useTranslations("helpPrefs");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const confirm = useConfirm();
  const refresh = useRefresh();
  const scopeLabel = useScopeLabel();
  const uid = useId();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(pref.text);
  const [scope, setScope] = useState(pref.scope);
  const change = useMutation({
    mutationFn: (work: () => Promise<unknown>) => work(),
    onSuccess: () => {
      setEditing(false);
      refresh();
    },
  });
  const proposed = pref.status === "proposed";
  const on = pref.status === "active";
  const source = t(`sources.${pref.source as "owner" | "correction" | "feedback" | "ignored" | "sleep"}`);
  const date = format.dateTime(new Date(pref.created_at), { dateStyle: "medium" });

  async function remove() {
    if (await confirm({ title: t("deleteConfirm"), description: t("deleteHint"), confirmLabel: t("delete"), destructive: true })) {
      change.mutate(() => deleteHelpPreference(pref.id));
    }
  }

  function save(e: FormEvent) {
    e.preventDefault();
    change.mutate(() => updateHelpPreference(pref.id, { text: text.trim(), scope }));
  }

  return (
    <li className={cn("flex flex-col gap-2 p-3", !on && !proposed && "opacity-60")} data-testid="help-rule">
      {editing ? (
        <form onSubmit={save} className="flex flex-col gap-2">
          <Label htmlFor={`${uid}-text`} className="sr-only">
            {t("edit")}
          </Label>
          <Input id={`${uid}-text`} value={text} maxLength={max} onChange={(e) => setText(e.target.value)} autoFocus className="text-base md:text-sm" />
          <div className="flex flex-wrap items-center gap-2">
            <Label htmlFor={`${uid}-scope`} className="text-xs text-muted-foreground">
              {t("scope")}
            </Label>
            <ScopeSelect id={`${uid}-scope`} value={scope} scopes={scopes} onChange={setScope} />
            <div className="ml-auto flex gap-1">
              <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
                {t("cancel")}
              </Button>
              <Button type="submit" size="sm" disabled={!text.trim() || change.isPending}>
                {t("save")}
              </Button>
            </div>
          </div>
        </form>
      ) : (
        <>
          <p className="text-sm">
            {pref.scope !== "all" && (
              <span className="mr-1.5 rounded-full border px-2 py-0.5 text-xs text-muted-foreground">{scopeLabel(pref.scope)}</span>
            )}
            {pref.text}
          </p>
          <p className="text-xs text-muted-foreground">
            {t("learned", { how: source, date })}
            {pref.evidence > 1 && ` · ${t("evidence", { n: pref.evidence })}`}
            {pref.source_conversation_id && (
              <>
                {" · "}
                <Link href={`/chat/${pref.source_conversation_id}`} className="underline">
                  {t("fromMessage")}
                </Link>
              </>
            )}
          </p>
          <div className="flex flex-wrap items-center gap-1">
            {proposed ? (
              <>
                <Button size="sm" disabled={change.isPending} onClick={() => change.mutate(() => decideHelpPreference(pref.id, true))}>
                  <Check /> {t("accept")}
                </Button>
                <Button size="sm" variant="outline" disabled={change.isPending} onClick={() => change.mutate(() => decideHelpPreference(pref.id, false))}>
                  <X /> {t("reject")}
                </Button>
              </>
            ) : (
              <label className="relative hit-area mr-1 flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={on}
                  disabled={change.isPending}
                  onChange={(e) => change.mutate(() => updateHelpPreference(pref.id, { status: e.target.checked ? "active" : "off" }))}
                />
                {t("enabled")}
              </label>
            )}
            <div className="ml-auto flex gap-1">
              <Button size="icon" variant="ghost" aria-label={t("edit")} title={t("edit")} onClick={() => setEditing(true)}>
                <Pencil />
              </Button>
              <Button size="icon" variant="ghost" aria-label={t("delete")} title={t("delete")} disabled={change.isPending} onClick={() => void remove()}>
                <Trash2 />
              </Button>
            </div>
          </div>
        </>
      )}
      {change.error && (
        <p role="alert" className="text-xs text-destructive">
          {toMessage(change.error).message}
        </p>
      )}
    </li>
  );
}

function AddRule({ scopes, max }: { scopes: string[]; max: number }) {
  const t = useTranslations("helpPrefs");
  const toMessage = useErrorMessage();
  const refresh = useRefresh();
  const uid = useId();
  const [text, setText] = useState("");
  const [scope, setScope] = useState("all");
  const add = useMutation({
    mutationFn: () => createHelpPreference({ text: text.trim(), scope }),
    onSuccess: () => {
      setText("");
      setScope("all");
      refresh();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    if (text.trim()) add.mutate();
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <Label htmlFor={`${uid}-text`}>{t("newRule")}</Label>
      <Input
        id={`${uid}-text`}
        value={text}
        maxLength={max}
        placeholder={t("newPlaceholder")}
        onChange={(e) => setText(e.target.value)}
        className="text-base md:text-sm"
      />
      <div className="flex flex-wrap items-center gap-2">
        <Label htmlFor={`${uid}-scope`} className="text-xs text-muted-foreground">
          {t("scope")}
        </Label>
        <ScopeSelect id={`${uid}-scope`} value={scope} scopes={scopes} onChange={setScope} />
        <Button type="submit" size="sm" className="ml-auto" disabled={!text.trim() || add.isPending}>
          <Plus /> {t("add")}
        </Button>
      </div>
      {add.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(add.error).message}
        </p>
      )}
    </form>
  );
}

/** Settings → Agents & memory → «Как мне помогать»: the rules about the form of answers. */
export function HelpSection() {
  const t = useTranslations("helpPrefs");
  const prefs = useQuery({ queryKey: helpKeys.all, queryFn: ({ signal }) => listHelpPreferences(signal) });
  const items = prefs.data?.items ?? [];
  const proposed = items.filter((p) => p.status === "proposed");
  const rules = items.filter((p) => p.status !== "proposed");
  return (
    <Card id="help">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {prefs.isPending && <LoadingState />}
        {prefs.isError && !prefs.data && <ErrorState error={prefs.error} onRetry={() => prefs.refetch()} />}
        {prefs.data && (
          <>
            {prefs.data.profile_locked && (
              <p className="rounded-xl border bg-accent/50 px-3 py-2 text-sm" role="note">
                {t("locked")}
              </p>
            )}
            {proposed.length > 0 && (
              <section className="flex flex-col gap-2" aria-label={t("proposedTitle")}>
                <h3 className="text-sm font-medium">{t("proposedTitle")}</h3>
                <ul className="flex flex-col divide-y divide-(--glass-line) overflow-hidden rounded-xl bg-surface pixel-frame empty:hidden">
                  {proposed.map((p) => (
                    <RuleRow key={`${p.id}:${p.updated_at}`} pref={p} scopes={prefs.data.scopes} max={prefs.data.max_chars} />
                  ))}
                </ul>
              </section>
            )}
            <section className="flex flex-col gap-2" aria-label={t("rulesTitle")}>
              {proposed.length > 0 && <h3 className="text-sm font-medium">{t("rulesTitle")}</h3>}
              {rules.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("empty")}</p>
              ) : (
                <ul className="flex flex-col divide-y divide-(--glass-line) overflow-hidden rounded-xl bg-surface pixel-frame empty:hidden">
                  {rules.map((p) => (
                    <RuleRow key={`${p.id}:${p.updated_at}`} pref={p} scopes={prefs.data.scopes} max={prefs.data.max_chars} />
                  ))}
                </ul>
              )}
            </section>
            <AddRule scopes={prefs.data.scopes} max={prefs.data.max_chars} />
          </>
        )}
      </CardContent>
    </Card>
  );
}
