import { scriptProvenanceSchema, topicSelectionSchema } from "#discovery";
import { z } from "zod";

export const videoTemplateSchema = z.enum([
  "kinetic_typography",
  "fact_cards",
  "animated_diagrams",
]);
export const projectCreateSchema = z.strictObject({ title: z.string().trim().min(1).max(120) });
export const projectSettingsSchema = projectCreateSchema.extend({
  template: videoTemplateSchema,
  language: z.enum(["en", "id"]),
  durationSeconds: z.literal([30, 60]),
});
export const projectUpdateSchema = projectSettingsSchema.partial();
export const scriptCreateSchema = z.strictObject({
  content: z.string().trim().min(1).max(6000),
  generationOperationId: z.uuid().optional(),
});

export const projectSchema = projectSettingsSchema.extend({
  id: z.uuid(),
  status: z.literal("draft"),
  createdAt: z.iso.datetime(),
  updatedAt: z.iso.datetime(),
});
export const projectListSchema = z.array(projectSchema);
export const scriptRevisionSchema = z.object({
  id: z.uuid(),
  revision: z.int().positive(),
  content: z.string(),
  inputMode: z.enum(["manual", "generated"]),
  provenance: scriptProvenanceSchema.nullish(),
  createdAt: z.iso.datetime(),
});
export const projectDetailSchema = projectSchema.extend({
  script: scriptRevisionSchema.nullable(),
  selectedTopic: topicSelectionSchema.nullish(),
  assets: z.array(
    z.object({
      id: z.uuid(),
      scriptRevisionId: z.uuid(),
      durationFrames: z.int().positive(),
      createdAt: z.iso.datetime(),
    }),
  ),
});

export type ProjectUpdate = z.output<typeof projectUpdateSchema>;
export type ProjectDetail = z.output<typeof projectDetailSchema>;
