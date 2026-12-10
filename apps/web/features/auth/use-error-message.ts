"use client";

import { useTranslations } from "next-intl";

import { ApiError } from "@/lib/api/errors";

/** Turn any thrown value into a localized, user-facing message (+ server error id). */
export function useErrorMessage() {
  const t = useTranslations("errors");
  return (error: unknown): { message: string; errorId: string | null } => {
    if (error instanceof ApiError) {
      const key = error.code as Parameters<typeof t>[0];
      // Every backend code has a text in messages/*.json (error-codes.test.ts checks it); an
      // unknown 4xx still says what the server said rather than a bare "something went wrong".
      const message = t.has(key)
        ? error.code === "provider_disabled"
          ? t("provider_disabled", { name: disabledProvider(error)?.name ?? "" })
          : t(key)
        : error.status >= 500
          ? t("server_error")
          : error.message || t("generic");
      return { message, errorId: error.errorId };
    }
    return { message: t("generic"), errorId: null };
  };
}

/** The provider a `provider_disabled` error names: turning it on is the fix. */
export function disabledProvider(error: unknown): { id: string; name: string } | null {
  if (!(error instanceof ApiError) || error.code !== "provider_disabled") return null;
  const details = error.details as { provider_id?: unknown; provider_name?: unknown } | null | undefined;
  if (typeof details?.provider_id !== "string" || typeof details.provider_name !== "string") return null;
  return { id: details.provider_id, name: details.provider_name };
}
