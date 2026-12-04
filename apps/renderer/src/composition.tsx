import { useEffect, useState } from "react";
import {
  AbsoluteFill,
  cancelRender,
  continueRender,
  delayRender,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import type { Scene, SceneManifest } from "@repo/contracts/scene-v1";

type Layer = Scene["layers"][number];
export type VideoProps = { manifest: SceneManifest };

export function Video({ manifest }: VideoProps) {
  const frame = useCurrentFrame();
  const [handle] = useState(() => delayRender("Load the bundled typeface"));
  useEffect(() => {
    const font = new FontFace("Orpheus", `url(${staticFile("DejaVuSans-Bold.ttf")})`);
    font
      .load()
      .then(() => {
        document.fonts.add(font);
        continueRender(handle);
      })
      .catch(cancelRender);
  }, [handle]);
  const subtitle = manifest.subtitle_cues.find(
    (cue) => frame >= cue.start_frame && frame < cue.end_frame,
  );

  return (
    <AbsoluteFill style={{ overflow: "hidden", fontFamily: "Orpheus, sans-serif" }}>
      {manifest.scenes.map((scene) => (
        <Sequence
          key={scene.scene_id}
          from={scene.start_frame}
          durationInFrames={scene.duration_frames}
        >
          <SceneFrame scene={scene} template={manifest.template} />
        </Sequence>
      ))}
      {subtitle ? (
        <div
          style={{
            position: "absolute",
            left: 46,
            right: 46,
            bottom: 62,
            backgroundColor: "#090b12",
            color: "white",
            borderRadius: 12,
            padding: "16px 20px",
            fontSize: 27,
            lineHeight: 1.3,
            textAlign: "center",
            overflowWrap: "anywhere",
          }}
        >
          {subtitle.text}
        </div>
      ) : null}
    </AbsoluteFill>
  );
}

function SceneFrame({ scene, template }: { scene: Scene; template: SceneManifest["template"] }) {
  const frame = useCurrentFrame();
  const progress = frame / scene.duration_frames;
  const fadeFrames = scene.transition_out.duration_frames;
  const opacity = fadeFrames ? Math.min(1, (scene.duration_frames - frame - 1) / fadeFrames) : 1;

  return (
    <AbsoluteFill style={{ backgroundColor: scene.background }}>
      <AbsoluteFill style={{ opacity }}>
        {template === "fact_cards" ? (
          <div
            style={{
              position: "absolute",
              inset: "125px 44px 248px",
              border: "3px solid #34d399",
              borderRadius: 34,
              backgroundColor: "#122627",
            }}
          />
        ) : null}
        {template === "animated_diagrams" ? (
          <AbsoluteFill
            style={{
              backgroundImage: "radial-gradient(#ffffff25 2px, transparent 2px)",
              backgroundSize: "36px 36px",
              maskImage: "linear-gradient(transparent, black 20%, black 70%, transparent)",
            }}
          />
        ) : null}
        {template === "kinetic_typography" ? (
          <div
            style={{
              position: "absolute",
              left: 58,
              top: 215,
              height: 6,
              width: 320 * progress + 32,
              backgroundColor: "#38bdf8",
            }}
          />
        ) : null}
        {scene.layers.map((layer) => (
          <LayerFrame key={layer.id} layer={layer} frame={frame} />
        ))}
        <div
          style={{
            position: "absolute",
            left: 54,
            top: 75,
            right: 54,
            height: 4,
            backgroundColor: "#ffffff26",
          }}
        >
          <div style={{ width: `${progress * 100}%`, height: 4, backgroundColor: "#e0f2fe" }} />
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

const iconPaths = {
  spark: "M12 1l2.5 8.5L23 12l-8.5 2.5L12 23l-2.5-8.5L1 12l8.5-2.5z",
  check: "M3 12l6 6L21 5l2 2-14 15-8-8z",
  arrow: "M3 10h13l-5-5 2-2 9 9-9 9-2-2 5-5H3z",
};

function LayerFrame({ layer, frame }: { layer: Layer; frame: number }) {
  const animation = layer.animation;
  const progress = animation
    ? interpolate(frame, [animation.start_frame, animation.end_frame], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 1;
  const preset = animation?.preset;
  const x = preset === "slide" ? (1 - progress) * -90 : 0;
  const y = preset === "fade_up" ? (1 - progress) * 44 : 0;
  const scale = preset === "scale_in" ? progress * 0.75 + 0.25 : 1;
  const style = {
    position: "absolute" as const,
    left: `${layer.x * 100}%`,
    top: `${layer.y * 100}%`,
    color: layer.color,
    transform: `translate(-50%, -50%) translate(${x}px, ${y}px) scale(${scale})`,
    opacity: preset === "typewriter" ? 1 : progress,
  };

  switch (layer.type) {
    case "text": {
      const characters = Array.from(layer.text);
      const visible =
        preset === "typewriter"
          ? characters.slice(0, Math.floor(progress * characters.length)).join("")
          : layer.text;
      const width = Math.min(layer.x, 1 - layer.x) * 1440 - 40;
      return (
        <div
          style={{
            ...style,
            width,
            fontSize: layer.font_size,
            lineHeight: 1.13,
            textAlign: "center",
            overflowWrap: "anywhere",
          }}
        >
          {visible}
        </div>
      );
    }
    case "shape": {
      const size = layer.size * 720;
      return (
        <div
          style={{
            ...style,
            width: size,
            height: size,
            backgroundColor: layer.color,
            borderRadius: layer.shape === "circle" ? "50%" : 16,
          }}
        />
      );
    }
    case "icon":
      return (
        <svg viewBox="0 0 24 24" width={layer.size * 720} height={layer.size * 720} style={style}>
          <path fill={layer.color} d={iconPaths[layer.name]} />
        </svg>
      );
    case "chart":
      return (
        <div
          style={{
            ...style,
            display: "flex",
            alignItems: "end",
            width: 330,
            height: 160,
            gap: 12,
            borderBottom: "2px solid currentColor",
          }}
        >
          {layer.values.map((value, index) => (
            <div
              key={index}
              style={{
                flex: 1,
                minHeight: 2,
                height: `${value * progress}%`,
                backgroundColor: layer.color,
                borderRadius: 5,
              }}
            />
          ))}
        </div>
      );
  }
}
