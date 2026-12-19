"use client";

import type { SkillOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";

import { Plus, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { deleteSkill, ideKeys, importSkill, listSkills, SKILL_DRAFT_KEY, updateSkill } from "@/lib/api/ide";

const textareaClass = "bg-background px-3 py-2 font-mono text-xs pixel-frame pixel-sunken";

function SkillItem({ skill }: { skill: SkillOut }) {
  const t = useTranslations("skills");
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ideKeys.skills });
  const toggle = useMutation({ mutationFn: () => updateSkill(skill.id, { enabled: !skill.enabled }), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: () => deleteSkill(skill.id), onSuccess: invalidate });
  return (
    <li className="flex flex-col gap-1 p-3" data-skill={skill.name}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium">
            <code>{skill.name}</code>
            <span className="ml-2 text-xs text-muted-foreground">{t(`source.${skill.source as "manual" | "import" | "task" | "builtin"}`)}</span>
          </p>
          <p className="text-sm text-muted-foreground">{skill.description}</p>
        </div>
        <div className="flex items-center gap-1">
          <label className="flex items-center gap-1.5 text-xs">
            <input type="checkbox" checked={skill.enabled} disabled={toggle.isPending} onChange={() => toggle.mutate()} />
            {t("enabled")}
          </label>
          {/* a built-in skill is switched off, not deleted: it would come back with the next release */}
          {skill.source !== "builtin" && (
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("delete")}
              onClick={async () => {
                if (await confirm({ title: t("deleteConfirm", { name: skill.name }), confirmLabel: t("delete"), destructive: true }))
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
        <pre className="mt-2 max-h-72 overflow-auto bg-muted p-3 text-xs whitespace-pre-wrap">{skill.body}</pre>
      </details>
    </li>
  );
}

/** Integrations → Skills (Sprint 17): SKILL.md how-tos agents read with skill_read. */
export function SkillsSection() {
  const t = useTranslations("skills");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [adding, setAdding] = useState(false);
  const [markdown, setMarkdown] = useState("");
  const [source, setSource] = useState("");
  const skills = useQuery({ queryKey: ideKeys.skills, queryFn: ({ signal }) => listSkills(signal) });
  // A draft made on a task page ("Save as a skill") opens here for review.
  useEffect(() => {
    const draft = window.sessionStorage.getItem(SKILL_DRAFT_KEY);
    if (!draft) return;
    window.sessionStorage.removeItem(SKILL_DRAFT_KEY);
    setMarkdown(draft); // eslint-disable-line react-hooks/set-state-in-effect
    setAdding(true);
  }, []);
  const save = useMutation({
    mutationFn: () => importSkill(markdown, source.trim()),
    onSuccess: () => {
      setMarkdown("");
      setSource("");
      setAdding(false);
      void queryClient.invalidateQueries({ queryKey: ideKeys.skills });
    },
  });
  return (
    <Card id="skills">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {!adding && (
          <Button className="self-start" onClick={() => setAdding(true)}>
            <Plus /> {t("add")}
          </Button>
        )}
        {adding && (
          <div className="flex flex-col gap-2 bg-surface p-4 pixel-frame">
            <Label htmlFor={`${uid}-md`}>{t("markdown")}</Label>
            <textarea
              id={`${uid}-md`}
              rows={12}
              value={markdown}
              onChange={(e) => setMarkdown(e.target.value)}
              className={textareaClass}
              placeholder={"---\nname: my-skill\ndescription: When to use it\n---\n\n1. …"}
            />
            <Label htmlFor={`${uid}-src`}>{t("sourceRef")}</Label>
            <Input id={`${uid}-src`} value={source} maxLength={300} onChange={(e) => setSource(e.target.value)} />
            <p className="text-xs text-muted-foreground">{t("trust")}</p>
            {save.error && (
              <p role="alert" className="text-destructive">
                {toMessage(save.error).message}
              </p>
            )}
            <div className="flex gap-2">
              <Button disabled={!markdown.trim() || save.isPending} onClick={() => save.mutate()}>
                {t("save")}
              </Button>
              <Button variant="ghost" onClick={() => setAdding(false)}>
                {t("cancel")}
              </Button>
            </div>
          </div>
        )}
        <ul className="flex flex-col divide-y divide-(--glass-line) overflow-hidden rounded-xl bg-surface pixel-frame empty:hidden">
          {skills.data?.map((s) => (
            <SkillItem key={s.id} skill={s} />
          ))}
        </ul>
        {skills.data?.length === 0 && !adding && <p className="text-muted-foreground">{t("none")}</p>}
      </CardContent>
    </Card>
  );
}
