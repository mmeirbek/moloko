"use client";

import { useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import type { Phase } from "../conversation/turns";
import { createCanvasOrb } from "./canvas2d";
import { ColorFade, type Emotion } from "./emotions";
import { createGlOrb, type OrbRenderer } from "./gl";
import { easeParams, modeOf, orbTargets, smoothLevel } from "./motion";

const MAX_DPR = 2;

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/**
 * The voice orb (issue #104): a soft living ball, no face. It breathes when idle, swells with the
 * voice that has the turn (`level`, read every frame), swirls while thinking and takes the colour
 * of the feeling being spoken. WebGL when it can; Canvas2D without WebGL or with «reduce motion».
 */
export function VoiceOrb({
  phase,
  emotion,
  level,
  className,
  forceFallback = false,
}: {
  phase: Phase;
  emotion: Emotion;
  /** The audio level now, 0…1 (the microphone while listening, moloko's voice while speaking). */
  level: () => number;
  className?: string;
  /** Draw with Canvas2D even if WebGL works (tests, screenshots). */
  forceFallback?: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const live = useRef({ phase, emotion, level });
  const wake = useRef<() => void>(() => {});
  // A lost WebGL context (rare: GPU reset, too many contexts) → a fresh canvas with the fallback.
  const [lost, setLost] = useState(false);

  useEffect(() => {
    live.current = { phase, emotion, level };
    wake.current();
  }, [phase, emotion, level]);

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const still = reducedMotion();
    const renderer: OrbRenderer | null = (!still && !forceFallback && !lost ? createGlOrb(el) : null) ?? createCanvasOrb(el);
    if (!renderer) return;

    const fade = new ColorFade(live.current.emotion);
    let params = orbTargets(modeOf(live.current.phase), 0, 0);
    let time = 0;
    let angle = 0;
    let lvl = 0;
    let last = performance.now();
    let clock = 0;
    let frame = 0;
    let quietFrames = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      const w = Math.max(1, Math.round(el.clientWidth * dpr));
      const h = Math.max(1, Math.round(el.clientHeight * dpr));
      if (el.width !== w || el.height !== h) {
        el.width = w;
        el.height = h;
      }
    };

    const draw = (now: number) => {
      frame = 0;
      const dt = Math.min(0.1, (now - last) / 1000); // after a pause: no jump
      last = now;
      clock += dt;
      const { phase: ph, emotion: em, level: getLevel } = live.current;
      fade.to(em, now);
      const mode = modeOf(ph);
      lvl = still ? 0 : smoothLevel(lvl, mode === "listening" || mode === "speaking" ? getLevel() : 0, dt);
      const target = orbTargets(mode, lvl, still ? 0 : clock);
      params = easeParams(params, target, dt);
      time += params.flow * dt;
      angle += params.swirl * dt;
      renderer.draw({
        ...params,
        time: 10 + time,
        angle,
        level: lvl,
        dark: document.documentElement.classList.contains("dark"),
        colors: fade.at(now),
      });
      // Reduced motion: draw only while the colour or the size is still changing.
      quietFrames = !fade.moving(now) && Math.abs(params.radius - target.radius) < 1e-3 ? quietFrames + 1 : 0;
      if (still && quietFrames > 30) return;
      if (document.visibilityState === "visible") frame = requestAnimationFrame(draw);
    };

    wake.current = () => {
      if (frame || document.visibilityState !== "visible") return;
      last = performance.now();
      quietFrames = 0;
      frame = requestAnimationFrame(draw);
    };

    const observer = new ResizeObserver(() => {
      resize();
      wake.current();
    });
    observer.observe(el);
    resize();
    const onVisible = () => wake.current();
    document.addEventListener("visibilitychange", onVisible);
    const onLost = (e: Event) => {
      e.preventDefault();
      setLost(true);
    };
    el.addEventListener("webglcontextlost", onLost);
    wake.current();

    return () => {
      cancelAnimationFrame(frame);
      frame = 0;
      wake.current = () => {};
      observer.disconnect();
      document.removeEventListener("visibilitychange", onVisible);
      el.removeEventListener("webglcontextlost", onLost);
      renderer.dispose();
    };
  }, [forceFallback, lost]);

  return (
    <canvas
      key={lost ? "fallback" : "gl"}
      ref={canvas}
      aria-hidden
      className={cn("block aspect-square", className)}
      data-testid="voice-orb"
      data-emotion={emotion}
    />
  );
}
