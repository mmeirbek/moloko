"use client";

import type { PersonaOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { Pencil, Plus, RotateCcw, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import { personaName } from "@/features/chat/persona-name";
import {
  createPersona,
  deletePersona,
  listPersonas,
  personaKeys,
  resetPersona,
  updatePersona,
} from "@/lib/api/personas";

/** The OpenAI speech voices (the provider reads answers aloud with the role's voice). */
const VOICES = ["alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse"];

const textareaClass = "bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken";

function PersonaEditor({ persona, onDone }: { persona?: PersonaOut; onDone: () => void }) {
  const t = useTranslations("personas");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [name, setName] = useState(persona?.name ?? "");
  const [emoji, setEmoji] = useState(persona?.emoji ?? "");
  const [summary, setSummary] = useState(persona?.summary ?? "");
  const [instructions, setInstructions] = useState(persona?.instructions ?? "");
  const [voice, setVoice] = useState(persona?.voice ?? "");
  const valid = Boolean(name.trim() && instructions.trim());
  const save = useMutation({
    mutationFn: () => {
      const body = { name: name.trim(), emoji: emoji.trim(), summary: summary.trim(), instructions };
      return persona ? updatePersona(persona.id, { ...body, voice }) : createPersona(body);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: personaKeys.all });
      onDone();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    if (valid) save.mutate();
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 bg-card p-4 pixel-frame">
      <div className="flex gap-2">
        <div className="flex w-20 flex-col gap-1.5">
          <Label htmlFor={`${uid}-emoji`}>{t("emoji")}</Label>
          <Input id={`${uid}-emoji`} value={emoji} maxLength={8} onChange={(e) => setEmoji(e.target.value)} />
        </div>
        <div className="flex flex-1 flex-col gap-1.5">
          <Label htmlFor={`${uid}-name`}>{t("name")}</Label>
          <Input id={`${uid}-name`} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} autoFocus />
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-summary`}>{t("summary")}</Label>
        <Input id={`${uid}-summary`} value={summary} maxLength={200} onChange={(e) => setSummary(e.target.value)} />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-instructions`}>{t("instructions")}</Label>
        <p className="text-xs text-muted-foreground">{t("instructionsHint")}</p>
        <textarea
          id={`${uid}-instructions`}
          rows={10}
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          className={textareaClass}
        />
      </div>
      {persona && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-voice`}>{t("voice")}</Label>
          <select
            id={`${uid}-voice`}
            value={voice}
            onChange={(e) => setVoice(e.target.value)}
            className="h-10 bg-background px-2 text-sm pixel-frame pixel-sunken"
          >
            <option value="">{t("voiceDefault")}</option>
            {VOICES.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
          <p className="text-xs text-muted-foreground">{t("voiceHint")}</p>
        </div>
      )}
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={!valid || save.isPending}>
          {t("save")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

function PersonaItem({ persona }: { persona: PersonaOut }) {
  const t = useTranslations("personas");
  const tBuiltin = useTranslations("personas.builtin");
  const confirm = useConfirm();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: personaKeys.all });
  const makeDefault = useMutation({
    mutationFn: () => updatePersona(persona.id, { is_default: !persona.is_default }),
    onSuccess: invalidate,
  });
  const reset = useMutation({ mutationFn: () => resetPersona(persona.id), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: () => deletePersona(persona.id), onSuccess: invalidate });
  const error = makeDefault.error ?? reset.error ?? remove.error;
  if (editing) return <PersonaEditor persona={persona} onDone={() => setEditing(false)} />;
  return (
    <li className="flex flex-col gap-2 bg-card p-4 pixel-frame" data-persona={persona.key}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium">
            {persona.emoji ? `${persona.emoji} ` : ""}
            {personaName(persona, (key) => tBuiltin(key as Parameters<typeof tBuiltin>[0]))}
            {persona.is_default && <span className="ml-2 text-xs text-muted-foreground">· {t("defaultBadge")}</span>}
          </p>
          {persona.summary && <p className="text-sm text-muted-foreground">{persona.summary}</p>}
        </div>
        <div className="flex gap-1">
          <label className="mr-2 flex items-center gap-1.5 text-xs">
            <input
              type="checkbox"
              checked={persona.is_default}
              disabled={makeDefault.isPending}
              onChange={() => makeDefault.mutate()}
            />
            {t("default")}
          </label>
          <Button size="icon" variant="ghost" aria-label={t("edit")} onClick={() => setEditing(true)}>
            <Pencil />
          </Button>
          {persona.builtin ? (
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("reset")}
              title={t("reset")}
              disabled={reset.isPending}
              onClick={async () => {
                if (await confirm({ title: t("resetConfirm", { name: persona.name }), confirmLabel: t("reset") }))
                  reset.mutate();
              }}
            >
              <RotateCcw />
            </Button>
          ) : (
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("delete")}
              disabled={remove.isPending}
              onClick={async () => {
                if (
                  await confirm({
                    title: t("deleteConfirm", { name: persona.name }),
                    confirmLabel: t("delete"),
                    destructive: true,
                  })
                )
                  remove.mutate();
              }}
            >
              <Trash2 />
            </Button>
          )}
        </div>
      </div>
      <details>
        <summary className="cursor-pointer text-xs text-muted-foreground">{t("show")}</summary>
        <pre className="mt-2 max-h-72 overflow-auto bg-muted p-3 text-xs whitespace-pre-wrap">{persona.instructions}</pre>
      </details>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </li>
  );
}

/** Settings → Agents: the roles moloko can take in chats (Sprint 13). */
export function PersonasSection() {
  const t = useTranslations("personas");
  const [adding, setAdding] = useState(false);
  const personas = useQuery({ queryKey: personaKeys.all, queryFn: ({ signal }) => listPersonas(signal) });
  return (
    <Card id="personas">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {!adding && (
          <Button className="self-start" onClick={() => setAdding(true)}>
            <Plus /> {t("add")}
          </Button>
        )}
        {adding && <PersonaEditor onDone={() => setAdding(false)} />}
        {personas.isPending && <LoadingState />}
        {personas.isError && !personas.data && <ErrorState error={personas.error} onRetry={() => personas.refetch()} />}
        <ul className="flex flex-col gap-3">
          {personas.data?.map((p) => (
            <PersonaItem key={p.id} persona={p} />
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
