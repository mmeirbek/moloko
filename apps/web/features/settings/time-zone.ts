import type { OutreachSettings } from "@moloko/shared-types";

export const browserZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

/**
 * The device's time zone, when the server still has the untouched default (UTC) and the
 * owner never chose one; otherwise null. Quiet hours and the digest run on this zone.
 */
export function zoneToAdopt(settings: OutreachSettings, device: string): string | null {
  if (settings.timezone_chosen) return null;
  if ((settings.timezone ?? "UTC") !== "UTC") return null;
  if (!device || device === "UTC" || device === "Etc/UTC") return null;
  return device;
}
