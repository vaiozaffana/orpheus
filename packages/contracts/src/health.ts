import { z } from "zod";

export const apiHealthSchema = z.object({ ok: z.literal(true), service: z.literal("api") });
