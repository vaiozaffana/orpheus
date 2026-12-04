import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { ProjectEditor } from "../features/projects/project-editor";
import { projectQuery } from "../features/projects/queries";

export const Route = createFileRoute("/_projects/projects/$projectId")({
  loader: ({ context, params }) =>
    context.queryClient.ensureQueryData(projectQuery(params.projectId)),
  component: ProjectPage,
});

function ProjectPage() {
  const { projectId } = Route.useParams();
  const { data } = useSuspenseQuery(projectQuery(projectId));
  return <ProjectEditor key={projectId} project={data} />;
}
