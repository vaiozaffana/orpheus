import { z } from "zod";

const provider = z.enum(["openai_compatible", "codex"]);
export const connectionSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  provider,
  revision: z.int().positive(),
  baseUrl: z.string().nullable(),
  modelId: z.string().nullable(),
  status: z.string(),
  version: z.string().nullable(),
  verifiedAt: z.iso.datetime().nullable(),
  capabilities: z.record(z.string(), z.unknown()),
});
export const connectionAvailabilitySchema = z.object({
  privateAi: z.boolean(),
  codexConfigured: z.boolean(),
});
export const planningConnectionSchema = z.strictObject({
  provider: z.literal("openai_compatible"),
  name: z.string().trim().min(1).max(100),
  baseUrl: z.url().max(500),
  modelId: z.string().trim().min(1).max(180),
  apiKey: z.string().min(1).max(2048),
  outputFormat: z.enum(["prompt_json", "json_object", "json_schema"]).optional(),
  tokenLimitField: z.enum(["max_tokens", "max_completion_tokens"]).optional(),
});
export const planningPatchSchema = planningConnectionSchema.omit({ provider: true }).partial();
export const modelDiscoverySchema = z.array(z.string()).nullable();
export type AiConnection = z.output<typeof connectionSchema>;
export type PlanningConnection = z.input<typeof planningConnectionSchema>;
export type PlanningPatch = z.input<typeof planningPatchSchema>;
