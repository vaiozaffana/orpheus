import { describe, expect, it } from "vitest";
import { z } from "zod";
import fixture from "../fixtures/scene-v1.json";
import published from "../scene-v1.schema.json";
import { sceneManifestSchema, sceneManifestShape } from "./scene-v1";

describe("USS v1", () => {
  it("accepts the shared sample and keeps the public JSON Schema aligned", () => {
    expect(sceneManifestSchema.parse(fixture).duration_frames).toBe(900);
    expect(z.toJSONSchema(sceneManifestShape, { reused: "ref" })).toEqual(published);
  });

  it.each([
    ["a remote asset", { src: "https://example.com/media.mp4" }],
    ["an executable layer", { type: "script", code: "console.log('fixture')" }],
    ["an invalid color", { color: "url(https://example.com/pixel)" }],
    ["an invalid frame span", { animation: { preset: "fade", start_frame: 90, end_frame: 10 } }],
  ])("rejects %s", (_description, changes) => {
    const manifest = structuredClone(fixture);
    Object.assign(manifest.scenes[0].layers[0], changes);
    expect(sceneManifestSchema.safeParse(manifest).success).toBe(false);
  });

  it("rejects overlap and gaps on the timeline", () => {
    const manifest = structuredClone(fixture);
    manifest.scenes[1].start_frame -= 1;
    expect(sceneManifestSchema.safeParse(manifest).success).toBe(false);
  });
});
