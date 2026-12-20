import { Bell, BookUser, Bot, Brain, CalendarDays, FileText, Monitor, Plug, Settings2, type IconComponent } from "@/components/icons";

/*
 * Settings, like the iPhone's: a short list of sections, each on its own page (owner: the long
 * page with a jump bar on top was pointless and awkward to scroll). In the order a new owner
 * needs them — without an AI provider nothing works.
 */
export const SECTIONS = ["ai", "notifications", "agents", "integrations", "appearance", "system"] as const;
export type SectionId = (typeof SECTIONS)[number];

export const SECTION_ICONS: Record<SectionId, IconComponent> = {
  ai: Brain,
  notifications: Bell,
  agents: Bot,
  integrations: Plug,
  appearance: Monitor,
  system: Settings2,
};

/** Up front: what the owner changes or checks; the rest is under «Дополнительно» (owner, 2026-12-20). */
export const ESSENTIAL: readonly SectionId[] = ["ai", "notifications", "integrations", "appearance"];
export const MORE: readonly SectionId[] = ["agents", "system"];

/** The other pages listed with the sections. Memory is its own place in the left bar since
 * 2026-12-20; the row here only leads there. */
export const MEMORY_PAGE = { href: "/memory", key: "memoryLink", icon: BookUser } as const;
export const COSTS_PAGE = { href: "/settings/costs", key: "costsLink", icon: CalendarDays } as const;
export const AUDIT_PAGE = { href: "/settings/audit", key: "auditLink", icon: FileText } as const;

/** Old addresses (`/settings#ai`, `#memory`) → the page that has it now. */
export function hrefForHash(hash: string): string | null {
  const id = hash.replace(/^#/, "");
  if (id === "memory") return "/memory";
  if (id === "profile" || id === "help" || id === "episodes") return `/memory#${id}`;
  return (SECTIONS as readonly string[]).includes(id) ? `/settings/${id}` : null;
}

export function isSection(value: string): value is SectionId {
  return (SECTIONS as readonly string[]).includes(value);
}
