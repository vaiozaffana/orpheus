import { z } from "zod";

export const webEnvSchema = z.object({
  VITE_API_URL: z.union([z.literal("/api"), z.url({ protocol: /^https?$/ })]).default("/api"),
});
export function parseWebEnv(environment: Record<string, unknown>) {
  return webEnvSchema.parse(environment);
}
