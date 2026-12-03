"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Label } from "@/components/ui/label";

import { defaultVoiceMode, loadVoiceMode, saveVoiceMode, SILENCE_MAX, SILENCE_MIN, type VoiceModeSettings } from "./settings";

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
  const change = (patch: Partial<VoiceModeSettings>) => {
    const next = { ...s, ...patch };
    setS(next);
    saveVoiceMode(next);
  };

  return (
    <fieldset className="mt-4 flex flex-col gap-3 border-t pt-4 text-sm" data-testid="voice-mode-settings">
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
