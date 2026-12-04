"use client";

import { useTranslations } from "next-intl";

import { ApiError } from "@/lib/api/errors";

const KNOWN = new Set([
  "invalid_credentials",
  "too_many_attempts",
  "invalid_password",
  "session_ttl_out_of_range",
  "invalid_profile_text",
  "profile_text_too_long",
  "agent_not_restorable",
  "agent_not_archived",
  "agent_name_taken",
  "invalid_contacts",
  "full_access_not_allowed",
  "password_required",
  "network_error",
  "csrf_failed",
  "validation_error",
  "not_authenticated",
  "database_unavailable",
  "redis_unavailable",
  "no_model_configured",
  "model_unavailable",
  "provider_disabled",
  "generation_in_progress",
  "encryption_unavailable",
  "provider_kind_unavailable",
  "sign_in_on_server",
  "conflict",
  "not_found",
  "agent_busy",
  "engine_stopped",
  "invalid_transition",
  "agent_archived",
  "idempotency_key_reused",
  "invalid_memory",
  "help_rule_rejected",
  "invalid_feedback",
  "memory_too_long",
  "limit_too_high",
  "approval_not_pending",
  "unknown_tool",
  "invalid_path",
  "category_fixed",
  "invalid_attachment",
  "attachment_too_large",
  "github_not_connected",
  "push_unavailable",
  "invalid_subscription",
  "budget_exceeded",
  "agent_budget_exceeded",
  "template_name_taken",
  "template_limit_reached",
  "agent_not_templatable",
  "ai_service_unavailable",
  "audio_too_large",
  "pdf_unavailable",
  "nothing_to_export",
  "invalid_recurrence",
  "invalid_timezone",
  "interval_too_short",
  "schedule_in_past",
  "invalid_schedule_target",
  "too_many_schedules",
  "passkeys_disabled",
  "passkey_rejected",
  "passkey_expired",
  "passkey_invalid",
  "passkey_limit_reached",
  "passkey_already_registered",
  "video_render_off",
  "video_render_busy",
  "video_render_finished",
  "video_bad_media",
  "video_no_script",
  "video_script_failed",
  "video_stock_failed",
  "video_too_many_scenes",
  "video_scene_too_long",
  "skill_builtin",
  "server_error",
] as const);
type KnownCode = typeof KNOWN extends Set<infer T> ? T : never;

/** Turn any thrown value into a localized, user-facing message (+ server error id). */
export function useErrorMessage() {
  const t = useTranslations("errors");
  return (error: unknown): { message: string; errorId: string | null } => {
    if (error instanceof ApiError) {
      const code = error.code as KnownCode;
      const message = KNOWN.has(code)
        ? code === "provider_disabled"
          ? t(code, { name: disabledProvider(error)?.name ?? "" })
          : t(code)
        : error.status >= 500
          ? t("server_error")
          : t("generic");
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
