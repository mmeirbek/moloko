/*
 * Voice mode settings (Sprint 21), per device like «read answers aloud»: a phone and a laptop
 * have different rooms and microphones.
 */

export type VoiceModeSettings = {
  /** Show the voice mode button in the chat. */
  enabled: boolean;
  /** Silence that ends the owner's turn. */
  silenceMs: number;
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

export const defaultVoiceMode: VoiceModeSettings = {
  enabled: true,
  silenceMs: 700,
  voice: "role",
  deviceVoice: "",
  showTimings: true,
  orb: true,
  emotionColors: true,
};

export function loadVoiceMode(): VoiceModeSettings {
  try {
    const raw = JSON.parse(window.localStorage.getItem(KEY) ?? "{}") as Partial<VoiceModeSettings>;
    const s = { ...defaultVoiceMode, ...raw };
    return {
      enabled: s.enabled !== false,
      silenceMs: Math.min(SILENCE_MAX, Math.max(SILENCE_MIN, Number(s.silenceMs) || defaultVoiceMode.silenceMs)),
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
