import { z } from "zod";

export const apiErrorSchema = z.object({
  error: z.enum([
    "unauthorized",
    "forbidden",
    "invalid_cursor",
    "validation_error",
    "user_not_found",
    "project_not_found",
    "asset_not_found",
    "run_not_found",
    "fixture_unavailable",
    "stale_preflight",
    "idempotency_conflict",
    "run_in_progress",
    "owner_capacity_reached",
    "rate_limited",
    "request_limit_unavailable",
    "invalid_run_transition",
    "fixture_script_too_long",
  ]),
});
export type ApiErrorCode = z.output<typeof apiErrorSchema>["error"];

export function apiError<Code extends ApiErrorCode>(error: Code) {
  return { error };
}
