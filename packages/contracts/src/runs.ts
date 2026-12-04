import { z } from "zod";

export const preflightInputSchema = z.strictObject({ scriptRevisionId: z.uuid() });
export const preflightSchema = z.object({
  planId: z.uuid(),
  status: z.literal("ready"),
  mode: z.literal("motion_graphics"),
  paymentSource: z.literal("demo"),
  narration: z.literal("captions_only"),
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
