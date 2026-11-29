import { api } from "./client";

/** Text to speech (Sprint 15): MP3, or an ApiError `tts_unavailable` (use the device's voice). */
export async function speakAudio(body: { message_id?: string; text?: string }): Promise<{ audio: Blob; language: string }> {
  const response = await api.stream("/voice/speak", { method: "POST", body });
  return { audio: await response.blob(), language: response.headers.get("X-Voice-Language") ?? "" };
}
