"use client";

/*
 * Voice mode (Sprint 21): the browser's sound — one AudioContext for the microphone and for
 * moloko's voice (iOS allows sound only from a context started by a tap), the listener that
 * turns microphone frames into utterances, and the clips the speech queue plays.
 *
 * Not unit-tested: it is a thin layer over Web Audio; the rules live in vad.ts, turns.ts and
 * speech-queue.ts. What can only be checked on a real iPhone is listed in the PR.
 */

import { languageOf } from "@/features/voice/read-aloud";

import type { Clip } from "./speech-queue";
import { EnergyVad, rms, type VadEvent } from "./vad";
import { concat, downsample, encodeWav } from "./wav";

const FRAME = 2048; // samples per microphone frame: ~43 ms at 48 kHz
const PREROLL_MS = 500; // kept before the detected start (the onset and the first syllable)
const MAX_UTTERANCE_MS = 60_000;

type WebkitWindow = Window & { webkitAudioContext?: typeof AudioContext };
type AudioSessionNavigator = Navigator & { audioSession?: { type: string } };

export function voiceModeSupported(): boolean {
  if (typeof window === "undefined") return false;
  const ctx = window.AudioContext ?? (window as WebkitWindow).webkitAudioContext;
  return !!ctx && !!navigator.mediaDevices?.getUserMedia;
}

export type ListenerEvents = {
  onSpeechStart: () => void;
  /** The utterance as a 16 kHz WAV; `endedAt` = when the voice really stopped (performance.now()). */
  onSpeechEnd: (wav: Blob, endedAt: number) => void;
  onMisfire: () => void;
  /** A short pause: the phrase so far as a WAV (it may be over; see `endUtterance`). */
  onPause?: (wav: Blob) => void;
  /** The owner went on speaking after a pause. */
  onResume?: () => void;
  /** Level 0…1 for the picture, about 23 times a second. */
  onLevel?: (level: number) => void;
  /** The microphone or the sound was taken away (call, Siri, screen lock). */
  onInterrupted: () => void;
};

export class VoiceAudio {
  readonly ctx: AudioContext;
  private stream: MediaStream | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private processor: ScriptProcessorNode | null = null;
  private mute: GainNode | null = null;
  private vad: EnergyVad;
  private preroll: Float32Array[] = [];
  private utterance: Float32Array[] | null = null;
  private utteranceMs = 0;
  private wakeLock: { release: () => Promise<void> } | null = null;
  private closed = false;
  /** moloko's voice passes through here: the orb reads its level (issue #104). */
  private readonly output: AnalyserNode;
  private readonly samples: Float32Array<ArrayBuffer>;
  private deviceSpeaking = false;
  /** Moloko is talking: ask for a louder, longer voice before calling it an interruption. */
  guarded = false;
  private muted = false;

  /**
   * Call synchronously inside the tap that opens voice mode: it creates and starts the one
   * AudioContext and wakes up the device voice, which iOS allows only within a user gesture.
   */
  constructor(
    private readonly events: ListenerEvents,
    silenceMs: number,
    pauseMs = 0,
  ) {
    const Ctx = window.AudioContext ?? (window as WebkitWindow).webkitAudioContext!;
    const session = (navigator as AudioSessionNavigator).audioSession;
    if (session) session.type = "play-and-record"; // Safari 17+: speaker and microphone together
    this.ctx = new Ctx();
    void this.ctx.resume().catch(() => undefined);
    if ("speechSynthesis" in window) {
      const warm = new SpeechSynthesisUtterance(" ");
      warm.volume = 0;
      window.speechSynthesis.speak(warm);
    }
    this.output = this.ctx.createAnalyser();
    this.output.fftSize = 512;
    this.output.connect(this.ctx.destination);
    this.samples = new Float32Array(this.output.fftSize);
    this.vad = new EnergyVad({ silenceMs, pauseMs });
    this.ctx.onstatechange = () => {
      // Safari: "interrupted" during a call or Siri; any browser: suspended by the system.
      if (!this.closed && this.ctx.state !== "running") this.events.onInterrupted();
    };
  }

  setSilence(ms: number, pauseMs = 0) {
    this.vad.setSilence(ms, pauseMs);
  }

  /** Open the microphone (echo cancellation on) and start listening. Throws when denied. */
  async startMic(): Promise<void> {
    this.stopMic();
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    if (this.closed) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    this.stream = stream;
    for (const track of stream.getAudioTracks()) {
      track.enabled = !this.muted;
      track.onended = () => !this.closed && this.events.onInterrupted();
      track.onmute = () => !this.closed && this.events.onInterrupted();
    }
    this.source = this.ctx.createMediaStreamSource(stream);
    // ScriptProcessor, not AudioWorklet: a worklet module is a script, and our CSP
    // ('strict-dynamic') would need a change that cannot be checked here on iOS (design doc).
    this.processor = this.ctx.createScriptProcessor(FRAME, 1, 1);
    this.processor.onaudioprocess = (e) => this.frame(new Float32Array(e.inputBuffer.getChannelData(0)));
    // Some browsers only run a processor connected to the output: connect it through silence.
    this.mute = this.ctx.createGain();
    this.mute.gain.value = 0;
    this.source.connect(this.processor);
    this.processor.connect(this.mute);
    this.mute.connect(this.ctx.destination);
    this.vad.reset();
    this.utterance = null;
    this.preroll = [];
  }

  stopMic() {
    if (this.processor) this.processor.onaudioprocess = null;
    this.source?.disconnect();
    this.processor?.disconnect();
    this.mute?.disconnect();
    this.stream?.getTracks().forEach((t) => {
      t.onended = null;
      t.onmute = null;
      t.stop();
    });
    this.stream = this.source = this.processor = this.mute = null;
  }

  get isMuted(): boolean {
    return this.muted;
  }

  /** The owner's mute button: the microphone sends nothing (a half-heard phrase is dropped). */
  setMuted(muted: boolean) {
    this.muted = muted;
    this.stream?.getAudioTracks().forEach((t) => (t.enabled = !muted));
    this.vad.reset();
    this.utterance = null;
    this.preroll = [];
  }

  /** After an interruption, from a tap: restart the sound and, if it is gone, the microphone. */
  async resume(): Promise<void> {
    await this.ctx.resume();
    const live = this.stream?.getAudioTracks().some((t) => t.readyState === "live" && !t.muted);
    if (!live) await this.startMic();
    this.vad.reset();
    this.utterance = null;
  }

  private frame(samples: Float32Array) {
    if (this.muted) return this.events.onLevel?.(0);
    const ms = (samples.length / this.ctx.sampleRate) * 1000;
    const level = rms(samples);
    this.events.onLevel?.(Math.min(1, level * 8));
    this.handle(this.vad.process(level, ms, this.guarded), samples, ms);
  }

  /** The phrase sounded finished at a pause: end it now, as if the whole silence had passed. */
  endUtterance() {
    if (!this.utterance) return;
    const quiet = this.vad.quietMs;
    this.end(this.vad.endNow(), quiet);
  }

  private handle(event: VadEvent, samples: Float32Array, ms: number) {
    if (this.utterance) {
      this.utterance.push(samples);
      this.utteranceMs += ms;
    } else {
      this.preroll.push(samples);
      const keep = Math.ceil(PREROLL_MS / ms);
      if (this.preroll.length > keep) this.preroll.shift();
    }
    if (event === "speechStart") {
      this.utterance = this.preroll;
      this.utteranceMs = this.preroll.length * ms;
      this.preroll = [];
      this.events.onSpeechStart();
    } else if (event === "pause" && this.utterance) {
      this.events.onPause?.(this.wav(this.utterance));
    } else if (event === "resume") {
      this.events.onResume?.();
    } else if (event === "misfire" || event === "speechEnd") {
      this.end(event, event === "speechEnd" ? this.vad.silenceMs : 0);
    } else if (this.utterance && this.utteranceMs >= MAX_UTTERANCE_MS) {
      this.vad.reset();
      this.end("speechEnd", 0);
    }
  }

  /** The utterance is over: `silence` ms of it were the quiet that ended it. */
  private end(event: VadEvent, silence: number) {
    const frames = this.utterance;
    this.utterance = null;
    if (event === "misfire") return this.events.onMisfire();
    if (event !== "speechEnd" || !frames) return;
    this.events.onSpeechEnd(this.wav(frames), performance.now() - silence);
  }

  private wav(frames: Float32Array[]): Blob {
    return encodeWav(downsample(concat(frames), this.ctx.sampleRate));
  }

  /** A server MP3 as a clip played through the shared context. */
  async mp3Clip(blob: Blob): Promise<Clip> {
    const buffer = await this.ctx.decodeAudioData(await blob.arrayBuffer());
    let source: AudioBufferSourceNode | null = null;
    let finish = () => {};
    return {
      play: () =>
        new Promise<void>((resolve) => {
          finish = resolve;
          source = this.ctx.createBufferSource();
          source.buffer = buffer;
          source.connect(this.output);
          source.onended = () => resolve();
          source.start();
        }),
      stop: () => {
        try {
          source?.stop();
        } catch {
          /* not started */
        }
        finish();
      },
    };
  }

  /** The device's own voice (Web Speech) for one sentence. */
  deviceClip(text: string, voiceName: string): Clip | null {
    if (!("speechSynthesis" in window)) return null;
    let finish = () => {};
    return {
      play: () =>
        new Promise<void>((resolve) => {
          finish = resolve;
          const utterance = new SpeechSynthesisUtterance(text);
          utterance.lang = languageOf(text);
          const voice = voiceName ? window.speechSynthesis.getVoices().find((v) => v.name === voiceName) : undefined;
          if (voice && voice.lang.slice(0, 2) === utterance.lang.slice(0, 2)) utterance.voice = voice;
          utterance.onstart = () => (this.deviceSpeaking = true);
          const done = () => {
            this.deviceSpeaking = false;
            resolve();
          };
          utterance.onend = done;
          utterance.onerror = done;
          window.speechSynthesis.speak(utterance);
        }),
      stop: () => {
        this.deviceSpeaking = false;
        window.speechSynthesis.cancel();
        finish();
      },
    };
  }

  /**
   * How loud moloko's voice is now, 0…1, for the orb. The device voice (Web Speech) cannot be
   * measured: while it talks, a soft made-up level that moves like speech.
   */
  outputLevel(): number {
    if (this.deviceSpeaking) {
      const t = performance.now() / 1000;
      return 0.3 + 0.2 * Math.abs(Math.sin(t * 7.3) * Math.sin(t * 2.1 + 1));
    }
    this.output.getFloatTimeDomainData(this.samples);
    return Math.min(1, rms(this.samples) * 5);
  }

  /** Keep the screen on while talking (Safari 16.4+, Chrome); re-taken when the page is shown again. */
  async keepAwake(): Promise<void> {
    const wl = (navigator as Navigator & { wakeLock?: { request: (t: "screen") => Promise<{ release: () => Promise<void> }> } }).wakeLock;
    if (!wl || this.closed || document.visibilityState !== "visible") return;
    try {
      this.wakeLock = await wl.request("screen");
    } catch {
      /* not allowed (low battery, older iOS PWA): the screen may dim */
    }
  }

  close() {
    this.closed = true;
    this.stopMic();
    void this.wakeLock?.release().catch(() => undefined);
    this.wakeLock = null;
    this.ctx.onstatechange = null;
    void this.ctx.close().catch(() => undefined);
  }
}
