import { Composition, registerRoot } from "remotion";
import fixture from "@repo/contracts/fixtures/scene-v1.json";
import { Video, type VideoProps } from "./composition.tsx";

const compositions = ["kinetic_typography", "fact_cards", "animated_diagrams"] as const;

function Root() {
  return compositions.map((template) => (
    <Composition
      key={template}
      id={template.replaceAll("_", "-")}
      width={720}
      height={1280}
      fps={30}
      durationInFrames={900}
      component={Video}
      defaultProps={{ manifest: { ...(fixture as VideoProps["manifest"]), template } }}
      calculateMetadata={({ props }: { props: VideoProps }) => ({
        durationInFrames: props.manifest.duration_frames,
      })}
    />
  ));
}

registerRoot(Root);
