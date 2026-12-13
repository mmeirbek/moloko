"use client";

import type { ProviderOut } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { listProviders, providerKeys } from "@/lib/api/providers";
import { useFormEdits } from "@/lib/form-edits";
import { getAiServices, searchKeys, searchStatus, updateAiServices } from "@/lib/api/search";
import { VoiceModeSettingsBlock } from "@/features/voice/conversation/settings-block";
import { autoReadEnabled, setAutoRead } from "@/features/voice/read-aloud";

/** Settings → Voice & search: which provider turns speech into text and builds the search index. */
export function AiServicesSection() {
  const t = useTranslations("aiServices");
  const ai = useQuery({ queryKey: searchKeys.ai, queryFn: ({ signal }) => getAiServices(signal) });
  if (!ai.data) return null;
  // Kept mounted: saving must not reset the form (and its "Saved" state).
  return <AiServicesForm data={ai.data} title={t("title")} />;
}

type AiServices = NonNullable<Awaited<ReturnType<typeof getAiServices>>>;

/** Who turns speech into text: the local models on the server (GigaAM for Russian and English when
 *  the service routes them there, Whisper for the rest), the provider, or nobody. */
function VoiceStatus({ data }: { data: AiServices }) {
  const t = useTranslations("aiServices");
  const local = data.local_stt_status;
  const model = data.local_stt_model ?? "";
  const ruEn = data.local_stt_ru_en_model ?? null;
  // The model the service loads first: GigaAM when it handles Russian and English.
  const primary = ruEn ?? model;
  return (
    <div className="flex flex-col gap-1 text-sm" data-testid="voice-engine">
      <p>
        {data.voice_engine === "local"
          ? ruEn
            ? t("voiceLocalSplit", { ruEn, model })
            : t("voiceLocal", { model: data.voice_model ?? model })
          : data.voice_engine === "provider"
            ? t("voiceProvider", { name: data.active_provider_name ?? "", model: data.voice_model ?? "" })
            : t("voiceNone")}
      </p>
      {local !== "off" && local !== "ready" && (
        <p className="text-xs text-muted-foreground">
          {local === "missing"
            ? t("localMissing", { model: primary })
            : local === "loading"
              ? t("localLoading", { model: primary })
              : t("localDown", { model: primary })}
        </p>
      )}
    </div>
  );
}

/** Who embeds texts for search by meaning: the local model on the server, the provider, or nobody. */
function SearchStatus({ data }: { data: AiServices }) {
  const t = useTranslations("aiServices");
  const local = data.local_embed_status;
  // "BAAI/bge-m3" → "bge-m3"
  const model = (data.local_embed_model ?? "").split("/").pop() ?? "";
  return (
    <div className="flex flex-col gap-1 text-sm" data-testid="search-engine">
      <p>
        {data.search_engine === "local"
          ? t("searchLocal", { model })
          : data.available
            ? t("active", { name: data.active_provider_name ?? "" })
            : t("unavailable")}
      </p>
      {local !== "off" && local !== "ready" && (
        <p className="text-xs text-muted-foreground">
          {local === "loading" ? t("embedLoading", { model }) : t("embedDown", { model })}
        </p>
      )}
    </div>
  );
}

function AiServicesForm({ data, title }: { data: AiServices; title: string }) {
  const t = useTranslations("aiServices");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const providers = useQuery({ queryKey: providerKeys.list, queryFn: ({ signal }) => listProviders(signal) });
  const status = useQuery({ queryKey: searchKeys.status, queryFn: ({ signal }) => searchStatus(signal) });
  const form = useFormEdits({
    provider: data.provider_id ?? "",
    voiceModel: data.transcription_model,
    embedModel: data.embedding_model,
    semantic: data.semantic_search,
  });
  const { provider, voiceModel, embedModel, semantic } = form.values;
  const capable = (providers.data ?? []).filter((p: ProviderOut) => p.kind === "openai" || p.kind === "mock");
  const save = useMutation({
    mutationFn: () =>
      updateAiServices({
        provider_id: provider || null,
        transcription_model: voiceModel.trim() || null,
        embedding_model: embedModel.trim() || null,
        semantic_search: semantic,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["ai"] });
      form.clear();
    },
  });
  return (
    <Card data-testid="ai-services">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <VoiceStatus data={data} />
          <SearchStatus data={data} />
          <div className="grid gap-3 sm:grid-cols-3 [&>*]:min-w-0">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="ai-provider">{t("provider")}</Label>
              <select
                id="ai-provider"
                value={provider}
                onChange={(e) => form.set("provider", e.target.value)}
                className="h-10 w-full min-w-0 bg-background px-2 text-base md:text-sm pixel-frame pixel-sunken"
              >
                <option value="">{t("auto")}</option>
                {capable.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="ai-voice">{t("voiceModel")}</Label>
              <Input id="ai-voice" value={voiceModel} onChange={(e) => form.set("voiceModel", e.target.value)} />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="ai-embed">{t("embedModel")}</Label>
              <Input id="ai-embed" value={embedModel} onChange={(e) => form.set("embedModel", e.target.value)} />
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="size-4" checked={semantic} onChange={(e) => form.set("semantic", e.target.checked)} />
            {data.search_engine === "local" ? t("semanticLocal") : t("semantic")}
          </label>
          {status.data && (
            <p className="text-xs text-muted-foreground">
              {t("index", { sources: status.data.sources, chunks: status.data.chunks, vectors: status.data.with_vectors })}
            </p>
          )}
          {save.error && (
            <p role="alert" className="text-sm text-destructive">
              {toMessage(save.error).message}
            </p>
          )}
          <Button type="submit" className="self-start" disabled={save.isPending}>
            {save.isSuccess ? t("saved") : t("save")}
          </Button>
        </form>
        <AutoReadSwitch />
        <VoiceModeSettingsBlock />
      </CardContent>
    </Card>
  );
}

/** Sprint 15: answers to spoken questions are read aloud (this device only). */
function AutoReadSwitch() {
  const t = useTranslations("voice");
  const [on, setOn] = useState(true);
  useEffect(() => setOn(autoReadEnabled()), []); // eslint-disable-line react-hooks/set-state-in-effect
  return (
    <label className="mt-4 flex items-center gap-2 border-t pt-4 text-sm">
      <input
        type="checkbox"
        checked={on}
        onChange={(e) => {
          setAutoRead(e.target.checked);
          setOn(e.target.checked);
        }}
      />
      {t("autoRead")}
    </label>
  );
}
