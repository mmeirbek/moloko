"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState } from "react";

import { Check, Copy, Trash2 } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { createToken, ideKeys, listTokens, revokeToken } from "@/lib/api/ide";

function CopyBlock({ text }: { text: string }) {
  const t = useTranslations("ide");
  const [copied, setCopied] = useState(false);
  return (
    <div className="relative">
      <pre className="overflow-x-auto bg-muted p-3 pr-12 text-xs whitespace-pre-wrap">{text}</pre>
      <Button
        size="icon"
        variant="ghost"
        className="absolute top-1 right-1"
        aria-label={t("copy")}
        onClick={() =>
          void navigator.clipboard.writeText(text).then(() => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), 2000);
          })
        }
      >
        {copied ? <Check /> : <Copy />}
      </Button>
    </div>
  );
}

/** Integrations → IDE (Sprint 17): access tokens and how to connect coding agents. */
export function IdeSection() {
  const t = useTranslations("ide");
  const format = useFormatter();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<string | null>(null);
  const tokens = useQuery({ queryKey: ideKeys.tokens, queryFn: ({ signal }) => listTokens(signal) });
  const create = useMutation({
    mutationFn: () => createToken(name.trim()),
    onSuccess: (out) => {
      setFresh(out.token);
      setName("");
      void queryClient.invalidateQueries({ queryKey: ideKeys.tokens });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => revokeToken(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ideKeys.tokens }),
  });
  const origin = typeof window === "undefined" ? "https://moloko" : window.location.origin;
  const token = fresh ?? "mlk_…";
  const mcp = `claude mcp add moloko --scope user \\\n  -e MOLOKO_URL=${origin} -e MOLOKO_TOKEN=${token} \\\n  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py`;
  const hook = `{"hooks": {"SessionEnd": [{"hooks": [{"type": "command",\n  "command": "MOLOKO_URL=${origin} MOLOKO_TOKEN=${token} uv run --script ~/moloko/apps/mcp/claude_code_hook.py"}]}]}}`;
  const active = tokens.data?.filter((x) => !x.revoked_at) ?? [];

  return (
    <Card id="ide">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${uid}-name`}>{t("newToken")}</Label>
          <div className="flex gap-2">
            <Input
              id={`${uid}-name`}
              value={name}
              maxLength={100}
              placeholder={t("namePlaceholder")}
              onChange={(e) => setName(e.target.value)}
            />
            <Button disabled={!name.trim() || create.isPending} onClick={() => create.mutate()}>
              {t("create")}
            </Button>
          </div>
        </div>
        {fresh && (
          <div className="flex flex-col gap-1 rounded-xl border border-dashed p-3" data-testid="fresh-token">
            <p className="font-medium">{t("copyNow")}</p>
            <CopyBlock text={fresh} />
          </div>
        )}
        {active.length > 0 && (
          <ul className="flex flex-col gap-2">
            {active.map((x) => (
              <li key={x.id} className="flex items-center justify-between gap-2 bg-surface p-3 pixel-frame">
                <span>
                  <span className="font-medium">{x.name}</span>{" "}
                  <code className="text-xs text-muted-foreground">{x.prefix}…</code>
                  <span className="block text-xs text-muted-foreground">
                    {x.last_used_at
                      ? t("lastUsed", { date: format.dateTime(new Date(x.last_used_at), { dateStyle: "short", timeStyle: "short" }) })
                      : t("neverUsed")}
                  </span>
                </span>
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label={t("revoke")}
                  disabled={revoke.isPending}
                  onClick={() => revoke.mutate(x.id)}
                >
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex flex-col gap-1">
          <p className="font-medium">{t("mcpTitle")}</p>
          <p className="text-xs text-muted-foreground">{t("mcpHint")}</p>
          <CopyBlock text={mcp} />
        </div>
        <div className="flex flex-col gap-1">
          <p className="font-medium">{t("hookTitle")}</p>
          <p className="text-xs text-muted-foreground">{t("hookHint")}</p>
          <CopyBlock text={hook} />
        </div>
        {(create.error ?? revoke.error) && (
          <p role="alert" className="text-sm text-destructive">
            {toMessage((create.error ?? revoke.error)!).message}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
