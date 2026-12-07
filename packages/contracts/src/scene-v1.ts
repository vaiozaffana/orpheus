import { z } from "zod";
import { videoTemplateSchema } from "./projects.ts";

const id = z.string().regex(/^[a-zA-Z0-9_-]{1,48}$/);
const frame = z.int().min(0).max(1800);
const color = z.string().regex(/^#[0-9a-fA-F]{6}$/);
const text = z.string().min(1).max(180);
const animation = z.strictObject({
  preset: z.enum(["fade", "fade_up", "slide", "scale_in", "typewriter"]),
  start_frame: frame,
  end_frame: frame,
});
const layer = z.strictObject({
  id,
  x: z.number().min(0.12).max(0.88),
  y: z.number().min(0.12).max(0.82),
  color,
  animation: animation.nullish(),
});
const size = z.number().min(0.05).max(0.4);
const scene = z.strictObject({
  schema_version: z.literal(1),
  scene_id: id,
  start_frame: frame,
  duration_frames: frame.min(12),
  background: color,
  layers: z
    .array(
      z.discriminatedUnion("type", [
        layer.extend({ type: z.literal("text"), text, font_size: z.int().min(24).max(92) }),
        layer.extend({ type: z.literal("shape"), shape: z.enum(["circle", "square"]), size }),
        layer.extend({ type: z.literal("icon"), name: z.enum(["spark", "check", "arrow"]), size }),
        layer.extend({
          type: z.literal("chart"),
          values: z.array(z.int().min(0).max(100)).min(1).max(8),
        }),
      ]),
    )
    .min(1)
    .max(12),
  narration_text: text.nullish(),
  transition_out: z.discriminatedUnion("preset", [
    z.strictObject({ preset: z.literal("cut"), duration_frames: z.literal(0) }),
    z.strictObject({
      preset: z.literal("fade_to_background"),
      duration_frames: z.int().min(1).max(30),
    }),
  ]),
});

export const sceneManifestShape = z.strictObject({
  schema_version: z.literal(1),
  template_version: z.literal(1),
  template: videoTemplateSchema,
  width: z.literal(720),
  height: z.literal(1280),
  fps: z.literal(30),
  duration_frames: z.literal([900, 1800]),
  codec: z.literal("h264"),
  audio: z.enum(["captions_only", "uploaded"]),
  asset_refs: z.array(z.uuid()).max(1),
  scenes: z.array(scene).min(1).max(16),
  subtitle_cues: z.array(z.strictObject({ start_frame: frame, end_frame: frame, text })).max(64),
});

export const sceneManifestSchema = sceneManifestShape.superRefine((manifest, ctx) => {
  const invalid = (message: string) => ctx.addIssue({ code: "custom", message });
  if (manifest.asset_refs.length !== (manifest.audio === "uploaded" ? 1 : 0))
    invalid("Narration reference does not match the audio mode.");
  const ids = new Set<string>();
  let end = 0;
  for (const scene of manifest.scenes) {
    if (ids.has(scene.scene_id)) invalid("Duplicate scene ID.");
    ids.add(scene.scene_id);
    if (scene.start_frame !== end) invalid("Scenes must form a continuous timeline.");
    end = scene.start_frame + scene.duration_frames;
    if (scene.transition_out.duration_frames > scene.duration_frames)
      invalid("Transition exceeds scene.");
    const layerIds = new Set<string>();
    for (const layer of scene.layers) {
      if (layerIds.has(layer.id)) invalid("Duplicate layer ID.");
      layerIds.add(layer.id);
      const animation = layer.animation;
      if (
        animation &&
        (animation.start_frame >= animation.end_frame ||
          animation.end_frame > scene.duration_frames)
      ) {
        invalid("Animation is outside the scene timeline.");
      }
    }
  }
  if (end !== manifest.duration_frames) invalid("Scene duration does not match the manifest.");
  let captionEnd = 0;
  for (const cue of manifest.subtitle_cues) {
    if (cue.start_frame < captionEnd || cue.end_frame <= cue.start_frame || cue.end_frame > end) {
      invalid("Subtitle cues must be in order and within the video timeline.");
    }
    captionEnd = cue.end_frame;
  }
});

export type SceneManifest = z.output<typeof sceneManifestSchema>;
export type Scene = SceneManifest["scenes"][number];
