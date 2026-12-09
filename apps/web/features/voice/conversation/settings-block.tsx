"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Label } from "@/components/ui/label";
import { listPickerModels, modelKeys } from "@/lib/api/chat";

import {
  defaultVoiceMode,
  loadVoiceMode,
  NUDGE_MAX,
  NUDGE_MIN,
  NUDGES_MAX,
  saveVoiceMode,
  SILENCE_MAX,
  SILENCE_MIN,
  type VoiceModeSettings,
} from "./settings";

/** Russian and English voices of this device (the list arrives late in some browsers). */
function useDeviceVoices(): SpeechSynthesisVoice[] {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const load = () => setVoices(window.speechSynthesis.getVoices().filter((v) => /^(ru|en)/i.test(v.lang)));
    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, []);
  return voices;
}

/** Settings → AI: voice mode on this device (Sprint 21). */
export function VoiceModeSettingsBlock() {
  const t = useTranslations("voiceMode.settings");
  const [s, setS] = useState<VoiceModeSettings>(defaultVoiceMode);
  useEffect(() => setS(loadVoiceMode()), []); // eslint-disable-line react-hooks/set-state-in-effect
  const voices = useDeviceVoices();
  const models = useQuery({ queryKey: modelKeys.picker, queryFn: ({ signal }) => listPickerModels(signal) });
  const change = (patch: Partial<VoiceModeSettings>) => {
    const next = { ...s, ...patch };
    setS(next);
    saveVoiceMode(next);
  };

  return (
    <fieldset className="mt-4 flex min-w-0 flex-col gap-3 border-t pt-4 text-sm" data-testid="voice-mode-settings">
      <legend className="sr-only">{t("title")}</legend>
      <p className="font-medium">{t("title")}</p>
      <p className="-mt-2 text-xs text-muted-foreground">{t("hint")}</p>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.enabled} onChange={(e) => change({ enabled: e.target.checked })} />
        {t("enabled")}
      </label>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="voice-silence">{t("silence", { seconds: (s.silenceMs / 1000).toFixed(1) })}</Label>
        <input
          id="voice-silence"
          type="range"
          min={SILENCE_MIN}
          max={SILENCE_MAX}
          step={100}
          value={s.silenceMs}
          onChange={(e) => change({ silenceMs: Number(e.target.value) })}
          className="w-full max-w-sm"
        />
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.smartEnd} onChange={(e) => change({ smartEnd: e.target.checked })} data-testid="voice-mode-smart-end" />
        {t("smartEnd")}
      </label>
      {s.smartEnd && <p className="-mt-2 text-xs text-muted-foreground">{t("smartEndHint")}</p>}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="voice-model">{t("model")}</Label>
        <select
          id="voice-model"
          value={s.model}
          onChange={(e) => change({ model: e.target.value })}
          className="h-10 max-w-sm bg-background px-2 text-base md:text-sm pixel-frame pixel-sunken"
          data-testid="voice-mode-model"
        >
          <option value="auto">{t("modelAuto")}</option>
          {(models.data ?? []).map((m) => (
            <option key={m.id} value={m.id}>
              {m.display_name || m.model}
            </option>
          ))}
        </select>
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.filler} onChange={(e) => change({ filler: e.target.checked })} />
        {t("filler")}
      </label>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.greet} onChange={(e) => change({ greet: e.target.checked })} data-testid="voice-mode-greet" />
        {t("greet")}
      </label>
      {s.greet && <p className="-mt-2 text-xs text-muted-foreground">{t("greetHint")}</p>}
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={s.nudgeSeconds > 0}
          onChange={(e) => change({ nudgeSeconds: e.target.checked ? defaultVoiceMode.nudgeSeconds : 0 })}
          data-testid="voice-mode-nudge"
        />
        {t("nudge")}
      </label>
      {s.nudgeSeconds > 0 && (
        <div className="flex flex-col gap-3 pl-6">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="voice-nudge-seconds">{t("nudgeSeconds", { seconds: s.nudgeSeconds })}</Label>
            <input
              id="voice-nudge-seconds"
              type="range"
              min={NUDGE_MIN}
              max={NUDGE_MAX}
              step={1}
              value={s.nudgeSeconds}
              onChange={(e) => change({ nudgeSeconds: Number(e.target.value) })}
              className="w-full max-w-sm"
            />
          </div>
          <div className="flex items-center gap-2">
            <Label htmlFor="voice-nudge-max">{t("nudgeMax")}</Label>
            <select
              id="voice-nudge-max"
              value={s.nudgeMax}
              onChange={(e) => change({ nudgeMax: Number(e.target.value) })}
              className="h-10 bg-background px-2 text-base md:text-sm pixel-frame pixel-sunken"
              data-testid="voice-mode-nudge-max"
            >
              {Array.from({ length: NUDGES_MAX }, (_, i) => i + 1).map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>
          <p className="text-xs text-muted-foreground">{t("nudgeHint")}</p>
        </div>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="voice-voice">{t("voice")}</Label>
        <select
          id="voice-voice"
          value={s.voice}
          onChange={(e) => change({ voice: e.target.value === "device" ? "device" : "role" })}
          className="h-10 max-w-sm bg-background px-2 text-base md:text-sm pixel-frame pixel-sunken"
        >
          <option value="role">{t("voiceRole")}</option>
          <option value="device">{t("voiceDevice")}</option>
        </select>
      </div>
      {voices.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="voice-device">{t("deviceVoice")}</Label>
          <select
            id="voice-device"
            value={s.deviceVoice}
            onChange={(e) => change({ deviceVoice: e.target.value })}
            className="h-10 max-w-sm bg-background px-2 text-base md:text-sm pixel-frame pixel-sunken"
          >
            <option value="">{t("deviceDefault")}</option>
            {voices.map((v) => (
              <option key={v.voiceURI} value={v.name}>
                {v.name} ({v.lang})
              </option>
            ))}
          </select>
        </div>
      )}
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.showTimings} onChange={(e) => change({ showTimings: e.target.checked })} />
        {t("timings")}
      </label>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={s.orb} onChange={(e) => change({ orb: e.target.checked })} data-testid="voice-mode-orb" />
        {t("orb")}
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={s.orb && s.emotionColors}
          disabled={!s.orb}
          onChange={(e) => change({ emotionColors: e.target.checked })}
          data-testid="voice-mode-emotions"
        />
        {t("emotionColors")}
      </label>
      {s.orb && s.emotionColors && <p className="-mt-2 text-xs text-muted-foreground">{t("emotionColorsHint")}</p>}
    </fieldset>
  );
}
