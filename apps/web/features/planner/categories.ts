import type { PlannerCategory, PlannerHabitIcon } from "@moloko/shared-types";

import {
  Bed,
  BookOpen,
  ChessKnight,
  Clapperboard,
  Code2,
  Coffee,
  Droplet,
  Dumbbell,
  Footprints,
  Leaf,
  ShoppingBag,
  Sparkles,
  Sunrise,
  Target,
  Users,
  Utensils,
  type IconComponent,
} from "@/components/icons";

// Colour by kind of activity (Tiimo, Structured): one hue per category, readable in both themes.
// `pill`: the filled capsule with its icon; `soft`: a tint for chips and the week bars.
export const CATEGORIES: Record<PlannerCategory, { icon: IconComponent; pill: string; soft: string; bar: string }> = {
  sleep: { icon: Bed, pill: "bg-indigo-500 text-white dark:bg-indigo-400 dark:text-indigo-950", soft: "bg-indigo-500/12 text-indigo-700 dark:text-indigo-300", bar: "bg-indigo-500 dark:bg-indigo-400" },
  morning: { icon: Sunrise, pill: "bg-amber-400 text-amber-950 dark:bg-amber-300", soft: "bg-amber-400/15 text-amber-800 dark:text-amber-200", bar: "bg-amber-400 dark:bg-amber-300" },
  focus: { icon: Target, pill: "bg-sky-600 text-white dark:bg-sky-400 dark:text-sky-950", soft: "bg-sky-500/12 text-sky-800 dark:text-sky-300", bar: "bg-sky-600 dark:bg-sky-400" },
  coding: { icon: Code2, pill: "bg-violet-600 text-white dark:bg-violet-400 dark:text-violet-950", soft: "bg-violet-500/12 text-violet-800 dark:text-violet-300", bar: "bg-violet-600 dark:bg-violet-400" },
  chess: { icon: ChessKnight, pill: "bg-stone-700 text-white dark:bg-stone-300 dark:text-stone-900", soft: "bg-stone-500/15 text-stone-800 dark:text-stone-200", bar: "bg-stone-700 dark:bg-stone-300" },
  tiktok: { icon: Clapperboard, pill: "bg-pink-600 text-white dark:bg-pink-400 dark:text-pink-950", soft: "bg-pink-500/12 text-pink-800 dark:text-pink-300", bar: "bg-pink-600 dark:bg-pink-400" },
  sport: { icon: Dumbbell, pill: "bg-emerald-600 text-white dark:bg-emerald-400 dark:text-emerald-950", soft: "bg-emerald-500/12 text-emerald-800 dark:text-emerald-300", bar: "bg-emerald-600 dark:bg-emerald-400" },
  meal: { icon: Utensils, pill: "bg-orange-500 text-white dark:bg-orange-300 dark:text-orange-950", soft: "bg-orange-500/12 text-orange-800 dark:text-orange-200", bar: "bg-orange-500 dark:bg-orange-300" },
  rest: { icon: Coffee, pill: "bg-teal-600 text-white dark:bg-teal-400 dark:text-teal-950", soft: "bg-teal-500/12 text-teal-800 dark:text-teal-300", bar: "bg-teal-600 dark:bg-teal-400" },
  social: { icon: Users, pill: "bg-rose-500 text-white dark:bg-rose-400 dark:text-rose-950", soft: "bg-rose-500/12 text-rose-800 dark:text-rose-300", bar: "bg-rose-500 dark:bg-rose-400" },
  errand: { icon: ShoppingBag, pill: "bg-slate-500 text-white dark:bg-slate-400 dark:text-slate-950", soft: "bg-slate-500/12 text-slate-700 dark:text-slate-300", bar: "bg-slate-500 dark:bg-slate-400" },
  other: { icon: Sparkles, pill: "bg-zinc-500 text-white dark:bg-zinc-400 dark:text-zinc-950", soft: "bg-zinc-500/12 text-zinc-700 dark:text-zinc-300", bar: "bg-zinc-500 dark:bg-zinc-400" },
};

export const CATEGORY_ORDER = Object.keys(CATEGORIES) as PlannerCategory[];

export const HABIT_ICONS: Record<PlannerHabitIcon, { icon: IconComponent; ring: string }> = {
  sleep: { icon: Bed, ring: "text-indigo-500 dark:text-indigo-400" },
  water: { icon: Droplet, ring: "text-sky-500 dark:text-sky-400" },
  sport: { icon: Dumbbell, ring: "text-emerald-600 dark:text-emerald-400" },
  reading: { icon: BookOpen, ring: "text-amber-500 dark:text-amber-300" },
  chess: { icon: ChessKnight, ring: "text-stone-600 dark:text-stone-300" },
  tiktok: { icon: Clapperboard, ring: "text-pink-600 dark:text-pink-400" },
  coding: { icon: Code2, ring: "text-violet-600 dark:text-violet-400" },
  meditate: { icon: Leaf, ring: "text-teal-600 dark:text-teal-400" },
  walk: { icon: Footprints, ring: "text-orange-500 dark:text-orange-300" },
  other: { icon: Sparkles, ring: "text-zinc-500 dark:text-zinc-400" },
};

export const HABIT_ICON_ORDER = Object.keys(HABIT_ICONS) as PlannerHabitIcon[];
