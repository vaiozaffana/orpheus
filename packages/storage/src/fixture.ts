import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readFile, rename, rm, rmdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import type { PutObjectInput } from "./types";

export function createFixtureStorage(directory: string) {
  const root = resolve(directory);
  const pathFor = (key: string) => resolve(root, createHash("sha256").update(key).digest("hex"));

  return {
    async putObject({ key, body }: Pick<PutObjectInput, "key"> & { body: Uint8Array | string }) {
      await mkdir(root, { recursive: true, mode: 0o700 });
      const temporaryDirectory = await mkdtemp(resolve(root, "write-"));
      const temp = resolve(temporaryDirectory, "object");
      try {
        await writeFile(temp, body, { mode: 0o600 });
        await rename(temp, pathFor(key));
      } finally {
        await rm(temp, { force: true });
        await rmdir(temporaryDirectory);
      }
    },
    getObject: (key: string) => readFile(pathFor(key)),
    deleteObject: (key: string) => rm(pathFor(key), { force: true }),
  };
}
