"use client";

import type { ProfileBlockOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState } from "react";

import { History, RefreshCw, Save, Sparkles } from "@/components/icons";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { OwnerSwitch } from "@/features/settings/owner-settings-cards";
import { ErrorState, LoadingState } from "@/features/system/query-state";
import {
  getProfile,
  profileKeys,
  profileRevisions,
  restoreProfileBlock,
  rewriteProfile,
  updateProfileBlock,
} from "@/lib/api/profile";
import { cn } from "@/lib/utils";

const textareaClass =
  "bg-background px-3 py-2 text-base md:text-sm card-frame";

function Revisions({
  blockKey,
  onRestored,
}: {
  blockKey: string;
  onRestored: () => void;
}) {
  const t = useTranslations("ownerProfile");
  const format = useFormatter();
  const revisions = useQuery({
    queryKey: profileKeys.revisions(blockKey),
    queryFn: ({ signal }) => profileRevisions(blockKey, signal),
  });
  const restore = useMutation({
    mutationFn: (revision: number) => restoreProfileBlock(blockKey, revision),
    onSuccess: onRestored,
  });
  return (
    <ol
      className="flex flex-col gap-2 border-l pl-3 text-sm"
      aria-label={t("history")}
    >
      {revisions.data?.map((r, i) => (
        <li key={r.revision} className="flex flex-col gap-1">
          <p className="text-xs text-muted-foreground">
            {t("version", { n: r.revision })} ·{" "}
            {t(`by.${r.changed_by as "user" | "agent" | "moloko"}`)} ·{" "}
            {format.dateTime(new Date(r.created_at), {
              dateStyle: "short",
              timeStyle: "short",
            })}
          </p>
          <p className="whitespace-pre-wrap text-muted-foreground">
            {r.content || "—"}
          </p>
          {i > 0 && (
            <Button
              size="sm"
              variant="ghost"
              className="self-start"
              disabled={restore.isPending}
              onClick={() => restore.mutate(r.revision)}
            >
              {t("restore")}
            </Button>
          )}
        </li>
      ))}
    </ol>
  );
}

function BlockEditor({ block, max }: { block: ProfileBlockOut; max: number }) {
  const t = useTranslations("ownerProfile");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [text, setText] = useState(block.content);
  const [history, setHistory] = useState(false);
  const refresh = () =>
    void queryClient.invalidateQueries({ queryKey: profileKeys.all });
  const save = useMutation({
    mutationFn: (body: { content?: string; locked?: boolean }) =>
      updateProfileBlock(block.key, body),
    onSuccess: refresh,
  });
  const tooLong = text.trim().length > max;
  const dirty = text.trim() !== block.content;
  const key = block.key as
    "about" | "goals" | "projects" | "skills" | "help_style";

  return (
    <div
      className="flex flex-col gap-2 bg-surface p-4 card-frame"
      data-profile-block={block.key}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label htmlFor={`${uid}-text`} className="font-medium">
          {t(`blocks.${key}.title`)}
        </Label>
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={block.locked}
            disabled={save.isPending}
            onChange={(e) => save.mutate({ locked: e.target.checked })}
          />
          {t("locked")}
        </label>
      </div>
      <p className="text-xs text-muted-foreground">{t(`blocks.${key}.hint`)}</p>
      <textarea
        id={`${uid}-text`}
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
        className={textareaClass}
        aria-invalid={tooLong}
        placeholder={t("empty")}
      />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p
          className={cn(
            "text-xs",
            tooLong ? "text-destructive" : "text-muted-foreground",
          )}
        >
          {t("chars", { count: text.trim().length, max })}
          {block.revision > 0 &&
            ` · ${t(`by.${block.updated_by as "user" | "agent" | "moloko"}`)} · ${format.dateTime(new Date(block.updated_at), { dateStyle: "short", timeStyle: "short" })}`}
        </p>
        <div className="flex gap-1">
          {block.revision > 1 && (
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("history")}
              aria-expanded={history}
              onClick={() => setHistory((v) => !v)}
            >
              <History />
            </Button>
          )}
          <Button
            size="sm"
            disabled={!dirty || tooLong || save.isPending}
            onClick={() => save.mutate({ content: text })}
          >
            <Save /> {t("save")}
          </Button>
        </div>
      </div>
      {history && <Revisions blockKey={block.key} onRestored={refresh} />}
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(save.error).message}
        </p>
      )}
    </div>
  );
}

/** Settings → Agents & memory: the owner's profile, always in the chat's and agents' prompts. */
export function ProfileSection() {
  const t = useTranslations("ownerProfile");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const profile = useQuery({
    queryKey: profileKeys.all,
    queryFn: ({ signal }) => getProfile(signal),
  });
  const rewrite = useMutation({
    mutationFn: rewriteProfile,
    onSuccess: (data) => queryClient.setQueryData(profileKeys.all, data),
  });
  return (
    <Card id="profile">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <OwnerSwitch field="profile_enabled" />
        {profile.isPending && <LoadingState />}
        {profile.isError && !profile.data && (
          <ErrorState error={profile.error} onRetry={() => profile.refetch()} />
        )}
        {profile.data && !profile.data.enabled && (
          <p className="text-sm text-muted-foreground">{t("off")}</p>
        )}
        {profile.data?.enabled && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-muted-foreground">
                <Sparkles className="mr-1 inline size-3.5" aria-hidden />
                {profile.data.last_consolidated_at
                  ? t("lastRewrite", {
                      date: format.dateTime(
                        new Date(profile.data.last_consolidated_at),
                        {
                          dateStyle: "medium",
                          timeStyle: "short",
                        },
                      ),
                    })
                  : t("neverRewritten")}
              </p>
              <Button
                variant="outline"
                size="sm"
                disabled={rewrite.isPending}
                onClick={() => rewrite.mutate()}
              >
                <RefreshCw
                  className={cn(rewrite.isPending && "animate-spin")}
                />{" "}
                {t("rewrite")}
              </Button>
            </div>
            {rewrite.error && (
              <p role="alert" className="text-sm text-destructive">
                {toMessage(rewrite.error).message}
              </p>
            )}
            {profile.data.blocks.map((b) => (
              // A new revision remounts the editor with the saved text.
              <BlockEditor
                key={`${b.key}:${b.revision}`}
                block={b}
                max={profile.data.max_chars}
              />
            ))}
          </>
        )}
      </CardContent>
    </Card>
  );
}
