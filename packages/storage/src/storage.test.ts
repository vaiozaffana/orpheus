import { mkdtemp, rmdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, it } from "vitest";
import { createFixtureStorage, readStorageConfig } from "./index";

it("keeps fixture object reads, replacement, and deletion inside an isolated directory", async () => {
  const directory = await mkdtemp(join(tmpdir(), "orpheus-storage-"));
  const settings = readStorageConfig({ STORAGE_FIXTURE_DIR: directory });
  expect(settings).toEqual({ backend: "fixture", directory });
  const storage = createFixtureStorage(directory);
  const key = "../project/fixture.mp4";
  try {
    await storage.putObject({ key, body: "original" });
    await storage.putObject({ key, body: Buffer.from("replacement") });
    await expect(storage.getObject(key)).resolves.toEqual(Buffer.from("replacement"));
  } finally {
    await storage.deleteObject(key);
    await rmdir(directory);
  }
  await expect(storage.getObject(key)).rejects.toMatchObject({ code: "ENOENT" });
});

it("requires an explicit R2 endpoint and credentials in production", () => {
  const env = { NODE_ENV: "production", R2_BUCKET: "private-assets" };
  expect(() => readStorageConfig({ ...env, STORAGE_BACKEND: "fixture" })).toThrow(/production/);
  expect(() => readStorageConfig(env)).toThrow(/R2_ENDPOINT/);

  const configured = {
    ...env,
    R2_ENDPOINT: "https://example.r2.cloudflarestorage.com/",
    R2_ACCESS_KEY_ID: "fixture-key",
    R2_SECRET_ACCESS_KEY: "fixture-secret",
  };
  expect(readStorageConfig(configured)).toMatchObject({
    backend: "r2",
    config: {
      endpoint: "https://example.r2.cloudflarestorage.com",
      bucket: "private-assets",
      region: "auto",
    },
  });
  expect(() => readStorageConfig({ ...configured, R2_ENDPOINT: "http://example.test" })).toThrow(
    /HTTPS origin/,
  );
});
