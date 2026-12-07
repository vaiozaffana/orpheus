import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { ProjectEditor, steps } from "../features/projects/project-editor";
import { projectQuery } from "../features/projects/queries";

export const Route = createFileRoute("/_projects/projects/$projectId")({
  validateSearch: (search: Record<string, unknown>): { step?: (typeof steps)[number] } => ({
    step: steps.find((step) => step === search.step),
  }),
  loader: ({ context, params }) =>
    context.queryClient.ensureQueryData(projectQuery(params.projectId)),
  component: ProjectPage,
});

function ProjectPage() {
  const { projectId } = Route.useParams();
  const { data } = useSuspenseQuery(projectQuery(projectId));
  const { step } = Route.useSearch();
  return (
    <ProjectEditor
      key={projectId}
      project={data}
      step={step ?? (data.script ? "review" : "discover")}
    />
  );
}
