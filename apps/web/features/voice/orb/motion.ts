/*
 * How the voice orb moves (issue #104): a pure function from the conversation's state and the
 * audio level to a few numbers, and gentle easing toward them every frame. The shader and the
 * fallback only draw these numbers, so the behaviour is tested without a GPU.
 */

import type { Phase } from "../conversation/turns";

export type OrbMode = "idle" | "listening" | "thinking" | "speaking" | "paused";

export function modeOf(phase: Phase): OrbMode {
  switch (phase) {
    case "listening":
    case "hearing":
      return "listening";
    case "transcribing":
    case "thinking":
      return "thinking";
    case "speaking":
      return "speaking";
    case "paused":
      return "paused";
    default:
      return "idle";
  }
}

export type OrbParams = {
  /** How fast the clouds inside flow (noise time per second). */
  flow: number;
  /** How much the clouds curl (domain warp). */
  warp: number;
  /** How fast the inside turns (radians per second). */
  swirl: number;
  /** Radius as a share of the canvas half-size (the rest is room for the halo). */
  radius: number;
  /** Halo strength 0…1. */
  glow: number;
  /** Grey-out 0…1 (paused). */
  desat: number;
};

const BASE_RADIUS = 0.7;
const TAU = Math.PI * 2;

/** What the orb is heading for. `level` 0…1 is the voice that matters now; `t` in seconds. */
export function orbTargets(mode: OrbMode, level: number, t: number): OrbParams {
  const breath = Math.sin(TAU * 0.18 * t); // ~5.5 s per breath, like resting breathing
  const l = Math.min(1, Math.max(0, level));
  switch (mode) {
    case "listening": // the owner's voice swells it
      return { flow: 0.16 + 0.2 * l, warp: 0.6 + 0.2 * l, swirl: 0.08, radius: BASE_RADIUS + 0.01 * breath + 0.09 * l, glow: 0.4 + 0.4 * l, desat: 0 };
    case "thinking": // no voice: a quicker swirl and a soft, faster pulse
      return { flow: 0.42, warp: 0.95, swirl: 0.32, radius: BASE_RADIUS - 0.015 + 0.012 * Math.sin(TAU * 0.8 * t), glow: 0.45, desat: 0 };
    case "speaking": // moloko's voice swells it and stirs the inside
      return { flow: 0.22 + 0.45 * l, warp: 0.7 + 0.45 * l, swirl: 0.12 + 0.1 * l, radius: BASE_RADIUS + 0.005 * breath + 0.1 * l, glow: 0.45 + 0.45 * l, desat: 0 };
    case "paused":
      return { flow: 0.03, warp: 0.5, swirl: 0.02, radius: BASE_RADIUS - 0.03, glow: 0.15, desat: 0.75 };
    case "idle":
      return { flow: 0.1, warp: 0.55, swirl: 0.05, radius: BASE_RADIUS + 0.012 * breath, glow: 0.35, desat: 0 };
  }
}

/** Exponential approach: frame-rate independent. `rate` per second. */
export function approach(current: number, target: number, dt: number, rate: number): number {
  return current + (target - current) * (1 - Math.exp(-dt * rate));
}

/** Size follows the voice quickly; everything else changes slowly and calmly. */
export function easeParams(current: OrbParams, target: OrbParams, dt: number): OrbParams {
  return {
    flow: approach(current.flow, target.flow, dt, 2),
    warp: approach(current.warp, target.warp, dt, 2),
    swirl: approach(current.swirl, target.swirl, dt, 2),
    radius: approach(current.radius, target.radius, dt, 10),
    glow: approach(current.glow, target.glow, dt, 4),
    desat: approach(current.desat, target.desat, dt, 2),
  };
}

/** An audio level smoothed for the eye: rises fast with a syllable, falls back softly. */
export function smoothLevel(previous: number, raw: number, dt: number): number {
  return approach(previous, Math.min(1, Math.max(0, raw)), dt, raw > previous ? 18 : 4);
}
