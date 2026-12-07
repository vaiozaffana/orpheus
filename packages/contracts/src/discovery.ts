import { z } from "zod";

export const categorySchema = z.enum(["trending", "emerging", "underrated", "evergreen"]);
export const providersSchema = z.enum(["tavily", "exa"]);
export const searchModeSchema = z.enum(["fixture", "tavily", "exa", "auto"]);
const evidenceSchema = z.object({
  id: z.uuid(),
  provider: z.enum(["fixture", "tavily", "exa"]),
  url: z.url({ protocol: /^https?$/ }),
  title: z.string(),
  snippet: z.string(),
  publishedAt: z.iso.date().nullable(),
  retrievedAt: z.iso.datetime({ offset: true }),
  providerScore: z.number().nullable(),
});
const modeSchema = z.enum(["fixture", "live"]);
const researchSchema = z.object({
  mode: modeSchema,
  topics: z.array(
    z.object({
      id: z.uuid(),
      title: z.string(),
      category: categorySchema.or(z.literal("candidate")),
      suggestedCategory: categorySchema,
      summary: z.string(),
      whyNow: z.string(),
      sources: z.array(evidenceSchema),
      signals: z.array(z.string()),
      confidence: z.enum(["low", "medium", "high"]),
      score: z.number().nullable(),
      scoreExplanation: z.string(),
    }),
  ),
  attemptedProviders: z.array(evidenceSchema.shape.provider),
  warnings: z.array(z.string()),
});
const citationSchema = z.object({ text: z.string(), sourceIds: z.array(z.uuid()) });
const draftSchema = z.object({
  mode: modeSchema,
  language: z.enum(["en", "id"]),
  title: z.string(),
  hook: z.string(),
  segments: z.array(citationSchema.extend({ id: z.string() })),
  claims: z.array(citationSchema),
  sources: z.array(evidenceSchema),
  warnings: z.array(z.string()),
  estimatedDurationSeconds: z.int().positive(),
});
export const topicSelectionSchema = z.object({
  title: z.string(),
  origin: z.enum(["manual", "fixture", "live"]),
  researchId: z.uuid().nullable(),
  topicId: z.uuid().nullable(),
  sources: z.array(evidenceSchema),
});
export const scriptProvenanceSchema = z.object({
  generationOperationId: z.uuid(),
  draft: draftSchema,
  edited: z.boolean(),
});
const operationSchema = z.object({
  id: z.uuid(),
  status: z.enum(["queued", "running", "succeeded", "failed", "needs_action"]),
  errorCode: z.string().nullable(),
  createdAt: z.iso.datetime(),
});
export const researchOperationSchema = operationSchema.extend({
  kind: z.literal("research"),
  result: researchSchema.nullable(),
});
export const scriptOperationSchema = operationSchema.extend({
  kind: z.literal("script"),
  result: draftSchema.nullable(),
});
export const discoverySchema = z.object({
  research: researchOperationSchema.nullable(),
  script: scriptOperationSchema.nullable(),
  providers: z.array(providersSchema),
  livePlanning: z.boolean(),
});

export type Evidence = z.output<typeof evidenceSchema>;
export type ScriptDraft = z.output<typeof draftSchema>;
export type SearchInput = {
  query: string;
  category: z.output<typeof categorySchema>;
  provider: z.output<typeof searchModeSchema>;
  approveUsage: boolean;
  allowFallback: boolean;
  maxRequests: 1 | 2;
};
export type SelectTopic = { title: string } | { researchId: string; topicId: string };
