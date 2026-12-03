import type { StorageConfig } from "./types";

export function readStorageConfig(
  env: Record<string, string | undefined>,
): { backend: "fixture"; directory: string } | { backend: "r2"; config: StorageConfig } {
  const production = env.NODE_ENV === "production";
  const backend = env.STORAGE_BACKEND || (production ? "r2" : "fixture");
  if (backend === "fixture") {
    if (production) throw new Error("Fixture storage requires a non-production environment.");
    return { backend, directory: required(env, "STORAGE_FIXTURE_DIR") };
  }
  if (backend !== "r2") throw new Error("STORAGE_BACKEND must be fixture or r2.");

  const endpoint = required(env, "R2_ENDPOINT");
  const url = URL.parse(endpoint);
  if (
    !url ||
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  ) {
    throw new Error("R2_ENDPOINT must be an HTTPS origin.");
  }

  return {
    backend,
    config: {
      endpoint: url.origin,
      region: env.R2_REGION || "auto",
      bucket: required(env, "R2_BUCKET"),
      accessKeyId: required(env, "R2_ACCESS_KEY_ID"),
      secretAccessKey: required(env, "R2_SECRET_ACCESS_KEY"),
      forcePathStyle: false,
    },
  };
}

function required(env: Record<string, string | undefined>, name: string) {
  const value = env[name];
  if (!value?.trim()) throw new Error(`${name} is required for this storage backend.`);
  return value;
}
