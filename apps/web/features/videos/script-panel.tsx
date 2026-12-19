"use client";

import type { VideoAssetOut, VideoProjectOut, VideoScene, VideoStudioStatus } from "@moloko/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

import { ArrowDown, ArrowUp, Loader2, Plus, Search, Sparkles, Trash2, X } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorMessage } from "@/features/auth/use-error-message";
import {
  addStockClip,
  mediaUrl,
  searchStock,
  updateVideoProject,
  uploadVideoMedia,
  videoKeys,
  writeVideoScript,
} from "@/lib/api/videos";
import { cn } from "@/lib/utils";

import { emptyScene, estimateSeconds, moveScene, withFoundPictures } from "./video-logic";

const textareaClass = "w-full bg-background px-3 py-2 text-base md:text-sm pixel-frame pixel-sunken";
const fieldClass = "text-base md:text-sm";

function Thumb({ asset }: { asset: VideoAssetOut }) {
  const src = mediaUrl(asset.id);
  return (
    <div className="aspect-[9/16] w-14 shrink-0 overflow-hidden rounded-md bg-muted">
      {asset.kind === "image" ? (
        // eslint-disable-next-line @next/next/no-img-element -- an authenticated media URL
        <img src={src} alt="" className="size-full object-cover" />
      ) : (
        <video src={`${src}#t=0.5`} muted playsInline preload="metadata" className="size-full object-cover" />
      )}
    </div>
  );
}

function StockPicker({
  projectId,
  scene,
  query,
  onPicked,
  onClose,
}: {
  projectId: string;
  scene: number;
  query: string;
  onPicked: () => void;
  onClose: () => void;
}) {
  const t = useTranslations("videos.script");
  const toMessage = useErrorMessage();
  const [q, setQ] = useState(query);
  const [asked, setAsked] = useState(query);
  const results = useQuery({
    queryKey: videoKeys.stock(asked),
    queryFn: ({ signal }) => searchStock(asked, signal),
    enabled: !!asked.trim(),
    staleTime: 60 * 60 * 1000,
  });
  const pick = useMutation({
    mutationFn: (item: { provider: "pexels" | "pixabay"; id: string }) =>
      addStockClip(projectId, { query: asked, provider: item.provider, clip_id: item.id, scene }),
    onSuccess: onPicked,
  });
  return (
    <div className="flex flex-col gap-2 border-t pt-2" data-testid="stock-picker">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setAsked(q.trim());
        }}
      >
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("stockPlaceholder")} className={fieldClass} />
        <Button type="submit" size="icon" variant="outline" aria-label={t("stockSearch")}>
          <Search />
        </Button>
        <Button type="button" size="icon" variant="ghost" onClick={onClose} aria-label={t("close")}>
          <X />
        </Button>
      </form>
      {results.isFetching && <Loader2 className="animate-spin" aria-label={t("loading")} />}
      {results.error && <p className="text-sm text-destructive">{toMessage(results.error).message}</p>}
      {pick.error && <p className="text-sm text-destructive">{toMessage(pick.error).message}</p>}
      {results.data && (
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {results.data.slice(0, 12).map((item) => (
            <li key={`${item.provider}-${item.id}`}>
              <button
                type="button"
                disabled={pick.isPending}
                onClick={() => pick.mutate({ provider: item.provider, id: item.id })}
                className="flex w-full flex-col gap-1 text-left"
              >
                {/* eslint-disable-next-line @next/next/no-img-element -- the provider's preview */}
                <img src={item.preview_url} alt="" className="aspect-[9/16] w-full rounded-md object-cover" loading="lazy" />
                <span className="truncate text-xs text-muted-foreground">
                  {t("clipMeta", { author: item.author, seconds: Math.round(item.duration_s) })}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {results.data?.length === 0 && <p className="text-sm text-muted-foreground">{t("stockNone")}</p>}
    </div>
  );
}

function SceneCard({
  index,
  count,
  scene,
  asset,
  projectId,
  stockOn,
  onChange,
  onMove,
  onRemove,
  onFile,
  onStockPicked,
  fresh,
}: {
  fresh: boolean;
  index: number;
  count: number;
  scene: VideoScene;
  asset: VideoAssetOut | undefined;
  projectId: string;
  stockOn: boolean;
  onChange: (scene: VideoScene) => void;
  onMove: (to: number) => void;
  onRemove: () => void;
  onFile: (file: File) => void;
  onStockPicked: () => void;
}) {
  const t = useTranslations("videos.script");
  const uid = useId();
  const file = useRef<HTMLInputElement>(null);
  const [stock, setStock] = useState(false);
  return (
    <li
      className={cn("flex flex-col gap-2 rounded-2xl bg-surface p-3 pixel-frame", fresh && "studio-rise")}
      style={fresh ? { animationDelay: `${index * 80}ms` } : undefined}
      data-testid="scene"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium">{t("scene", { n: index + 1 })}</p>
        <div className="flex">
          <Button size="icon" variant="ghost" disabled={index === 0} onClick={() => onMove(index - 1)} aria-label={t("up")}>
            <ArrowUp />
          </Button>
          <Button size="icon" variant="ghost" disabled={index === count - 1} onClick={() => onMove(index + 1)} aria-label={t("down")}>
            <ArrowDown />
          </Button>
          <Button size="icon" variant="ghost" onClick={onRemove} aria-label={t("remove")}>
            <Trash2 />
          </Button>
        </div>
      </div>
      <Label htmlFor={`${uid}-say`} className="text-xs text-muted-foreground">
        {t("say")}
      </Label>
      <textarea
        id={`${uid}-say`}
        rows={3}
        value={scene.say ?? ""}
        onChange={(e) => onChange({ ...scene, say: e.target.value })}
        className={textareaClass}
      />
      <Label htmlFor={`${uid}-screen`} className="text-xs text-muted-foreground">
        {t("onScreen")}
      </Label>
      <Input
        id={`${uid}-screen`}
        value={scene.on_screen ?? ""}
        maxLength={200}
        onChange={(e) => onChange({ ...scene, on_screen: e.target.value })}
        className={fieldClass}
      />
      <div className="flex items-start gap-2">
        {asset && <Thumb asset={asset} />}
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <Label htmlFor={`${uid}-visual`} className="text-xs text-muted-foreground">
            {t("visual")}
          </Label>
          <Input
            id={`${uid}-visual`}
            value={scene.visual_query ?? ""}
            maxLength={200}
            onChange={(e) => onChange({ ...scene, visual_query: e.target.value })}
            placeholder={t("visualPlaceholder")}
            className={fieldClass}
          />
          {asset && (
            <p className="truncate text-xs text-muted-foreground">
              {asset.source === "own" ? t("ownFile") : asset.attribution}
            </p>
          )}
          <div className="flex flex-wrap gap-1">
            <input
              ref={file}
              type="file"
              accept="video/*,image/*"
              className="hidden"
              onChange={(e) => {
                const picked = e.target.files?.[0];
                if (picked) onFile(picked);
                e.target.value = "";
              }}
            />
            <Button size="sm" variant="outline" onClick={() => file.current?.click()}>
              {t("myFile")}
            </Button>
            {stockOn && (
              <Button size="sm" variant="outline" onClick={() => setStock((v) => !v)} aria-expanded={stock}>
                {asset && asset.source !== "own" ? t("otherStock") : t("stock")}
              </Button>
            )}
            {asset && (
              <Button size="sm" variant="ghost" onClick={() => onChange({ ...scene, asset_id: null })}>
                {t("noVisual")}
              </Button>
            )}
          </div>
        </div>
      </div>
      {stock && (
        <StockPicker
          projectId={projectId}
          scene={index}
          query={scene.visual_query ?? ""}
          onPicked={() => {
            setStock(false);
            onStockPicked();
          }}
          onClose={() => setStock(false)}
        />
      )}
    </li>
  );
}

/** While moloko writes: scene cards on their way, shimmering (they resolve into the script). */
function WritingPlaceholder() {
  return (
    <ol className="flex flex-col gap-2" aria-hidden data-testid="script-placeholder">
      {[0, 1, 2, 3].map((i) => (
        <li key={i} className="studio-placeholder studio-sheen flex gap-3 rounded-xl p-3" style={{ opacity: 1 - i * 0.18 }}>
          <span className="aspect-[9/16] w-12 shrink-0 rounded-md bg-card/60" />
          <span className="flex flex-1 flex-col gap-2 pt-1">
            <span className="h-3 w-1/3 rounded bg-card/70" />
            <span className="h-2.5 w-11/12 rounded bg-card/60" />
            <span className="h-2.5 w-3/4 rounded bg-card/60" />
          </span>
        </li>
      ))}
    </ol>
  );
}

/** «Сценарий»: the hook and the scene cards (what to say, big text, what is shown). */
export function ScriptPanel({ project, status }: { project: VideoProjectOut; status: VideoStudioStatus | undefined }) {
  const t = useTranslations("videos.script");
  const uid = useId();
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const saved = JSON.stringify([project.hook, project.scenes]);
  const [base, setBase] = useState(saved);
  const [hook, setHook] = useState(project.hook);
  const [scenes, setScenes] = useState<VideoScene[]>(project.scenes);
  // bumped when moloko wrote a new script: its scene cards rise in one after another
  const [generation, setGeneration] = useState(0);
  // The server's script changed (moloko wrote it, another device saved): take it over —
  // unless the owner is editing; then only the pictures a render just found are taken.
  if (saved !== base) {
    const editing = base !== "" && JSON.stringify([hook, scenes]) !== base;
    setBase(saved);
    if (editing) {
      setScenes(withFoundPictures(scenes, project.scenes));
    } else {
      setHook(project.hook);
      setScenes(project.scenes);
    }
  }
  const dirty = JSON.stringify([hook, scenes]) !== saved;
  const refresh = () => void queryClient.invalidateQueries({ queryKey: videoKeys.project(project.id) });
  const save = useMutation({
    mutationFn: (next: VideoScene[]) => updateVideoProject(project.id, { hook, scenes: next }),
    onSuccess: (out) => queryClient.setQueryData(videoKeys.project(project.id), out),
  });
  const write = useMutation({
    mutationKey: videoKeys.write(project.id),
    mutationFn: () => writeVideoScript(project.id),
    onSuccess: (out) => {
      queryClient.setQueryData(videoKeys.project(project.id), out);
      setGeneration((g) => g + 1);
    },
  });
  const upload = useMutation({
    mutationFn: async ({ index, file }: { index: number; file: File }) => {
      const kind = file.type.startsWith("image/") ? "image" : "clip";
      const asset = await uploadVideoMedia(project.id, kind, file, file.name);
      const next = scenes.map((s, i) => (i === index ? { ...s, asset_id: asset.id } : s));
      setScenes(next);
      return updateVideoProject(project.id, { hook, scenes: next });
    },
    onSuccess: (out) => queryClient.setQueryData(videoKeys.project(project.id), out),
  });
  const assets = new Map(project.assets.map((a) => [a.id, a]));
  const error = save.error ?? write.error ?? upload.error;
  return (
    <section className="flex flex-col gap-3" aria-label={t("title")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          {t("length", { seconds: estimateSeconds(scenes), count: scenes.length })}
        </p>
        <Button
          variant="outline"
          size="sm"
          disabled={write.isPending || dirty}
          title={dirty ? t("saveFirst") : undefined}
          onClick={() => write.mutate()}
          data-testid="write-script"
        >
          {write.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
          {scenes.length ? t("rewrite") : t("write")}
        </Button>
      </div>
      {write.isPending && <p className="text-sm text-muted-foreground">{t("writing")}</p>}
      {write.isPending && <WritingPlaceholder />}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${uid}-hook`}>{t("hook")}</Label>
        <Input id={`${uid}-hook`} value={hook} maxLength={200} onChange={(e) => setHook(e.target.value)} className={fieldClass} />
        <p className="text-xs text-muted-foreground">{t("hookHint")}</p>
      </div>
      <ol key={generation} className={cn("flex flex-col gap-2", write.isPending && "hidden")}>
        {scenes.map((scene, i) => (
          <SceneCard
            key={i}
            fresh={generation > 0}
            index={i}
            count={scenes.length}
            scene={scene}
            asset={scene.asset_id ? assets.get(scene.asset_id) : undefined}
            projectId={project.id}
            stockOn={!!status?.stock_providers.length}
            onChange={(next) => setScenes(scenes.map((s, k) => (k === i ? next : s)))}
            onMove={(to) => setScenes(moveScene(scenes, i, to))}
            onRemove={() => setScenes(scenes.filter((_, k) => k !== i))}
            onFile={(file) => upload.mutate({ index: i, file })}
            onStockPicked={refresh}
          />
        ))}
      </ol>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => setScenes([...scenes, emptyScene()])}>
          <Plus /> {t("addScene")}
        </Button>
        <Button disabled={!dirty || save.isPending} onClick={() => save.mutate(scenes)} data-testid="save-script">
          {t("save")}
        </Button>
        {dirty && (
          <Button variant="ghost" onClick={() => setBase("")}>
            {t("undo")}
          </Button>
        )}
      </div>
      {upload.isPending && <p className="text-sm text-muted-foreground">{t("uploading")}</p>}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </section>
  );
}
