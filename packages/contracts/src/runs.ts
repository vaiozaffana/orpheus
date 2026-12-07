import { z } from "zod";

export const preflightInputSchema = z.strictObject({
  scriptRevisionId: z.uuid(),
  animationMode: z.enum(["motion_graphics", "illustrated", "generative"]).optional(),
  narrationAssetId: z.uuid().optional(),
  planningConnectionId: z.uuid().optional(),
  executionConnectionId: z.uuid().optional(),
  budgetLimitUsd: z
    .string()
    .regex(/^\d{1,6}(?:\.\d{1,2})?$/)
    .optional(),
  maxPlanningTokens: z.int().min(2048).max(32768).optional(),
  maxHarnessCalls: z.int().min(1).max(32).optional(),
  maxHarnessSeconds: z.int().min(10).max(900).optional(),
  acknowledgeProviderUsage: z.boolean().optional(),
});
export type PreflightInput = z.input<typeof preflightInputSchema>;
export const narrationSchema = z.object({
  id: z.uuid(),
  language: z.enum(["id", "en"]),
  durationFrames: z.int().positive(),
});
export const preflightSchema = z.object({
  planId: z.uuid(),
  status: z.literal("ready"),
  mode: z.literal("motion_graphics"),
  paymentSource: z.enum(["demo", "byok_and_codex_subscription"]),
  narration: z.enum(["captions_only", "uploaded"]),
  estimateUsd: z.object({ min: z.string(), max: z.string() }).nullable().default(null),
  warnings: z.array(z.string()).default([]),
  maxPlanningTokens: z.int().positive().nullable().default(null),
  maxHarnessCalls: z.int().positive().nullable().default(null),
  maxHarnessSeconds: z.int().positive().nullable().default(null),
  expiresAt: z.iso.datetime(),
});
export const startRunSchema = z.strictObject({ planId: z.uuid(), confirmed: z.literal(true) });
export const runStatusSchema = z.enum([
  "queued",
  "running",
  "cancelling",
  "succeeded",
  "failed",
  "cancelled",
  "needs_action",
]);
export const runAcceptedSchema = z.object({ runId: z.uuid(), status: runStatusSchema });
export const runSchema = runAcceptedSchema.extend({
  projectId: z.uuid(),
  stage: z.enum(["planning", "narration", "scenes", "rendering", "qc"]).nullable(),
  progress: z.int().min(0).max(100),
  lastEventSeq: z.int().nonnegative(),
  assetId: z.uuid().nullable(),
  errorCode: z.string().nullable(),
  canResume: z.boolean(),
});
export const runEventSchema = z.object({
  schemaVersion: z.literal(1),
  seq: z.int().positive(),
  type: z.string(),
  payload: z.record(z.string(), z.unknown()),
  createdAt: z.iso.datetime(),
});

export type ProductionRun = z.output<typeof runSchema>;
