import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, rm, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { isAbsolute, join } from "node:path";
import { promisify } from "node:util";
import { bundle } from "@remotion/bundler";
import { makeCancelSignal, renderMedia, selectComposition } from "@remotion/renderer";
import { sceneManifestSchema } from "@repo/contracts/scene-v1";
import { createFixtureStorage, readStorageConfig } from "@repo/storage";
import { verifyVideo } from "./quality.ts";

async function main() {
  const [input, objectKey, narration] = process.argv.slice(2);
  if (!input || !objectKey || process.argv.length > 5)
    throw new Error("Usage: render <manifest.json> <private-object-key> [validated-narration.wav]");
  if ((await stat(input)).size > 256_000) throw new Error("USS manifest is too large.");
  const parsed = sceneManifestSchema.safeParse(JSON.parse(await readFile(input, "utf8")));
  if (!parsed.success) throw new Error("Invalid USS v1 manifest.");
  const chrome = process.env.ORPHEUS_CHROME_EXECUTABLE;
  if (!chrome || !isAbsolute(chrome))
    throw new Error("Set ORPHEUS_CHROME_EXECUTABLE to an installed Chromium or Chrome executable.");
  const storage = readStorageConfig(process.env);
  if (storage.backend !== "fixture")
    throw new Error("The local renderer requires fixture storage.");

  const manifest = parsed.data;
  if (manifest.audio === "uploaded" ? !narration || !isAbsolute(narration) : narration)
    throw new Error("Narration file and approved audio mode must match.");
  const work = await mkdtemp(join(tmpdir(), "orpheus-render-"));
  const { cancel, cancelSignal } = makeCancelSignal();
  const timeout = setTimeout(cancel, 420_000);
  const parent = process.ppid;
  const parentWatch = setInterval(() => {
    if (process.ppid !== parent) cancel();
  }, 1_000);
  process.once("SIGTERM", cancel);
  try {
    const serveUrl = await bundle({
      entryPoint: join(import.meta.dirname, "index.tsx"),
      publicDir: join(import.meta.dirname, "../public"),
      outDir: join(work, "bundle"),
    });
    const browserExecutable = join(import.meta.dirname, "../bin/offline-chromium");
    const inputProps = { manifest };
    const composition = await selectComposition({
      serveUrl,
      id: manifest.template.replaceAll("_", "-"),
      inputProps,
      browserExecutable,
      cancelSignal,
    });
    const outputLocation = join(work, "output.mp4");
    let progress = -1;
    await renderMedia({
      codec: "h264",
      pixelFormat: "yuv420p",
      colorSpace: "bt709",
      muted: true,
      composition,
      serveUrl,
      inputProps,
      outputLocation,
      browserExecutable,
      cancelSignal,
      concurrency: 1,
      disallowParallelEncoding: true,
      x264Preset: "veryfast",
      onProgress: (status) => {
        const step = Math.floor(status.progress * 10);
        if (step > progress) {
          progress = step;
          process.stderr.write(`Rendering ${step * 10}%\n`);
        }
      },
    });
    let finalLocation = outputLocation;
    if (narration) {
      finalLocation = join(work, "with-narration.mp4");
      await promisify(execFile)(
        process.env.ORPHEUS_FFMPEG || "ffmpeg",
        [
          "-v",
          "error",
          "-nostdin",
          "-i",
          outputLocation,
          "-f",
          "wav",
          "-i",
          narration,
          "-map",
          "0:v:0",
          "-map",
          "1:a:0",
          "-af",
          "loudnorm=I=-16:TP=-1.5:LRA=11,apad",
          "-t",
          String(manifest.duration_frames / 30),
          "-c:v",
          "copy",
          "-c:a",
          "aac",
          "-ar",
          "48000",
          "-movflags",
          "+faststart",
          finalLocation,
        ],
        { timeout: 60_000 },
      );
    }
    verifyVideo(finalLocation, manifest.duration_frames, Boolean(narration));
    if ((await stat(finalLocation)).size > 64 * 1024 * 1024)
      throw new Error("The render exceeded the local size limit.");
    const bytes = await readFile(finalLocation);
    await createFixtureStorage(storage.directory).putObject({ key: objectKey, body: bytes });
    console.log(
      JSON.stringify({
        checksum: createHash("sha256").update(bytes).digest("hex"),
        durationFrames: manifest.duration_frames,
      }),
    );
  } finally {
    clearTimeout(timeout);
    clearInterval(parentWatch);
    process.off("SIGTERM", cancel);
    await rm(work, { recursive: true, force: true });
  }
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.message : "Local rendering failed.");
  process.exitCode = 1;
});
