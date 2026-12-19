"use client";

import { useEffect, useRef, useState } from "react";

const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

/** Recorder format the browser can make (Safari: mp4, Chrome/Firefox: webm/ogg). */
export function pickType(isSupported: (type: string) => boolean): string | undefined {
  return TYPES.find((type) => isSupported(type));
}

export function extensionFor(type: string): string {
  if (type.includes("mp4")) return "m4a";
  if (type.includes("ogg")) return "ogg";
  return "webm";
}

/** "1:05" */
export function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export type Recording = { blob: Blob; filename: string; seconds: number };

const MAX_SECONDS = 10 * 60;

/** The phone's microphone into one recording (iOS Safari makes audio/mp4, others webm/ogg). */
export function useRecorder(onDone: (recording: Recording) => void) {
  const [state, setState] = useState<"idle" | "recording">("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const keep = useRef(true);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  });

  const stopTracks = () => {
    recorder.current?.stream.getTracks().forEach((track) => track.stop());
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
  };

  useEffect(() => () => {
    keep.current = false;
    if (recorder.current?.state === "recording") recorder.current.stop();
    stopTracks();
  }, []);

  const start = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("unsupported");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true } });
    } catch {
      setError("denied");
      return;
    }
    const type = pickType((t) => MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    chunks.current = [];
    keep.current = true;
    const began = Date.now();
    rec.ondataavailable = (e) => {
      if (e.data.size) chunks.current.push(e.data);
    };
    rec.onstop = () => {
      stopTracks();
      setState("idle");
      if (!keep.current) return;
      const mime = rec.mimeType || type || "audio/webm";
      const blob = new Blob(chunks.current, { type: mime });
      done.current({ blob, filename: `voice.${extensionFor(mime)}`, seconds: Math.round((Date.now() - began) / 1000) });
    };
    recorder.current = rec;
    rec.start(1000);
    setSeconds(0);
    setState("recording");
    timer.current = setInterval(() => {
      const elapsed = Math.round((Date.now() - began) / 1000);
      setSeconds(elapsed);
      if (elapsed >= MAX_SECONDS && rec.state === "recording") rec.stop();
    }, 500);
  };

  const finish = (save: boolean) => {
    keep.current = save;
    if (recorder.current?.state === "recording") recorder.current.stop();
  };

  return { state, seconds, error, start, stop: () => finish(true), cancel: () => finish(false) };
}
