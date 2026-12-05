/*
 * Voice mode settings (Sprint 21), per device like «read answers aloud»: a phone and a laptop
 * have different rooms and microphones.
 */

export type VoiceModeSettings = {
  /** Show the voice mode button in the chat. */
  enabled: boolean;
  /** Silence that always ends the owner's turn. */
  silenceMs: number;
  /** End the turn at a short pause when the phrase sounds finished (end-of-turn.ts). */
  smartEnd: boolean;
  /** The model of spoken answers: "auto" = the server's fastest (CHAT_VOICE_MODEL), else a model id. */
  model: string;
  /** A short «Сейчас…» when the answer's first word takes long. */
  filler: boolean;
  /** moloko greets first when voice mode opens. */
  greet: boolean;
  /** After moloko's reply, seconds of the owner's silence before one short follow-up (0 = never). */
  nudgeSeconds: number;
  /** Follow-ups in a row before moloko waits for the owner. */
  nudgeMax: number;
  /** "role": the server's voice for the chat's role (Kokoro or the provider); "device": this device's own. */
  voice: "role" | "device";
  /** The device voice to use (name from speechSynthesis), "" = the default for the language. */
  deviceVoice: string;
  /** Show how long the answer took to start (end of speech → first word). */
  showTimings: boolean;
  /** The living orb (issue #104); off = the simple circle. */
  orb: boolean;
  /** The orb takes the colour of the answer's feeling (the model marks it; costs nothing extra). */
  emotionColors: boolean;
};

const KEY = "moloko.voiceMode";
export const SILENCE_MIN = 500;
export const SILENCE_MAX = 1500;
export const NUDGE_MIN = 4;
export const NUDGE_MAX = 30;
export const NUDGES_MAX = 2;

export const defaultVoiceMode: VoiceModeSettings = {
  enabled: true,
  silenceMs: 700,
  smartEnd: true,
  model: "auto",
  filler: false,
  greet: true,
  nudgeSeconds: 8,
  nudgeMax: 1,
  voice: "role",
  deviceVoice: "",
  showTimings: true,
  orb: true,
  emotionColors: true,
};

const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));

export function loadVoiceMode(): VoiceModeSettings {
  try {
    const raw = JSON.parse(window.localStorage.getItem(KEY) ?? "{}") as Partial<VoiceModeSettings>;
    const s = { ...defaultVoiceMode, ...raw };
    return {
      enabled: s.enabled !== false,
      silenceMs: clamp(Number(s.silenceMs) || defaultVoiceMode.silenceMs, SILENCE_MIN, SILENCE_MAX),
      smartEnd: s.smartEnd !== false,
      model: typeof s.model === "string" && s.model ? s.model : "auto",
      filler: s.filler === true,
      greet: s.greet !== false,
      // 0 = off; otherwise within the slider's range
      nudgeSeconds: Number(s.nudgeSeconds) === 0 ? 0 : clamp(Number(s.nudgeSeconds) || defaultVoiceMode.nudgeSeconds, NUDGE_MIN, NUDGE_MAX),
      nudgeMax: clamp(Math.round(Number(s.nudgeMax)) || defaultVoiceMode.nudgeMax, 1, NUDGES_MAX),
      voice: s.voice === "device" ? "device" : "role",
      deviceVoice: typeof s.deviceVoice === "string" ? s.deviceVoice : "",
      showTimings: s.showTimings !== false,
      orb: s.orb !== false,
      emotionColors: s.emotionColors !== false,
    };
  } catch {
    return defaultVoiceMode;
  }
}

export function saveVoiceMode(settings: VoiceModeSettings) {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(settings));
  } catch {
    /* private mode: lasts for this page only */
  }
}
