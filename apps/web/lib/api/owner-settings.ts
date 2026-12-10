import type { OwnerSettingsIn, OwnerSettingsOut } from "@moloko/shared-types";

import { api } from "./client";

export const ownerSettingsKeys = { all: ["owner-settings"] as const };

/** Settings → Background work: background models and switches that the server's .env sets by default. */
export const getOwnerSettings = (signal?: AbortSignal) => api.request<OwnerSettingsOut>("/owner-settings", { signal });
/** Only the fields sent change; null = back to the server's value. */
export const updateOwnerSettings = (body: OwnerSettingsIn) =>
  api.request<OwnerSettingsOut>("/owner-settings", { method: "PATCH", body });
