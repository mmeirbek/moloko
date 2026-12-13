import type { OutreachSettings } from "@moloko/shared-types";

/**
 * What Save sends: the server's latest settings with only the fields the owner changed in the
 * form on top. The form is filled once, so a field the server changed meanwhile (linking
 * Telegram turns `telegram` on) would otherwise be written back with its old value.
 */
export function outreachToSave<T extends OutreachSettings>(opened: OutreachSettings, edited: T, latest: OutreachSettings): T {
  const changed = Object.fromEntries(
    Object.entries(edited).filter(([k, v]) => opened[k as keyof OutreachSettings] !== v),
  );
  return { ...edited, ...latest, ...changed };
}
