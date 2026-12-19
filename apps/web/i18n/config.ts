/** The interface is Russian only (owner's decision, 2026-12-20). */
export const locales = ["ru"] as const;
export type Locale = (typeof locales)[number];

export const defaultLocale: Locale = "ru";
/** The browser's IANA time zone (set by TimeZoneSync), so dates show the owner's local time. */
export const TIMEZONE_COOKIE = "moloko_tz";

/** A time zone name the runtime knows (e.g. "Asia/Almaty"); anything else is ignored. */
export function isTimeZone(value: unknown): value is string {
  if (typeof value !== "string" || value.length === 0 || value.length > 64) return false;
  try {
    new Intl.DateTimeFormat("en", { timeZone: value });
    return true;
  } catch {
    return false;
  }
}
